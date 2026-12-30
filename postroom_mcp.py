"""Local MCP stdio bridge. Only routes declared by Postroom can be called."""
import asyncio
import base64
import json
import os
import re
import subprocess
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import quote

import httpx
from jsonschema import Draft202012Validator
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8787"
app = Server("postroom")
HELP = {
    "/jobs": "List jobs or approve a plan for scheduled publishing. Use Unix seconds.",
    "/jobs/{jid}": "Move a job with when. Omitting when cancels the job.",
    "/bulk": "Validate plans with preview=true or schedule the entire batch.",
    "/media": "Import one local file from the configured import folder by relative filename.",
    "/media/{fid}": "Return a small attachment as base64 or a local browser link for large files.",
    "/settings/{provider}": "Configure or connect a provider. Complete sign-in in the browser.",
    "/oauth/{provider}/callback": "Browser OAuth callback. Complete through the sign-in page.",
    "/respond/{mid}/{action}": "Draft, archive or explicitly approve and send a reply.",
    "/creative": "Generate creative assets. Some actions use paid AI.",
    "/writer": "Read writing configuration or generate platform copy.",
}


def schema():
    command = "import server,json;print(json.dumps(server.app.openapi()))"
    return json.loads(subprocess.check_output(
        [ROOT / ".venv/bin/python", "-B", "-c", command], cwd=ROOT,
        stderr=subprocess.DEVNULL, timeout=45, env={**os.environ,"PYTHONNOUSERSITE":"1"}
    ))


def build(spec):
    routes = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            name = "postroom_" + method + "_" + (re.sub(r"[^a-zA-Z0-9]+","_",path).strip("_") or "home")
            fields = {}
            required = []
            for param in op.get("parameters", []):
                key = param["name"]
                fields[key] = param["schema"]
                if param.get("required"):
                    required.append(key)
            body = op.get("requestBody")
            if body:
                if path == "/media":
                    fields["filename"] = {"type":"string","minLength":1}
                    required.append("filename")
                else:
                    fields["body"] = body["content"]["application/json"]["schema"]
                    if body.get("required"):
                        required.append("body")
            if method != "get" or path.startswith("/oauth/"):
                fields["confirm"] = {"type":"boolean","const":True,"description":"User approved this specific action."}
                required.append("confirm")
            shape = dict(type="object",properties=fields,required=required,additionalProperties=False)
            if "#/components/" in json.dumps(shape):
                shape["components"] = spec["components"]
            description = method.upper()+" "+path+" · "+op["summary"]+". "+HELP.get(path,"")
            if name in routes:
                raise RuntimeError("Duplicate tool name")
            routes[name] = (types.Tool(name=name,description=description,inputSchema=shape),path,method,op)
    return routes


routes = build(schema())


@app.list_tools()
async def listing():
    return [item[0] for item in routes.values()]


def attachment(filename):
    folder = Path(os.environ.get("POSTROOM_IMPORT_DIR", ROOT/"data"/"imports")).resolve()
    if Path(filename).is_absolute():
        raise ValueError("Use a relative import filename.")
    path = (folder/filename).resolve()
    if not path.is_relative_to(folder) or not path.is_file() or path.suffix.lower() not in {".mp4",".jpg",".jpeg",".png",".pdf"}:
        raise ValueError("Select an existing supported file in the Postroom import directory.")
    return path


async def invoke(name, args, transport=None):
    tool, path, method, op = routes[name]
    if "confirm" in tool.inputSchema["required"] and args.get("confirm") is not True:
        raise ValueError("Confirm the action first.")
    query = {}
    for param in op.get("parameters", []):
        k = param["name"]
        if param["in"] == "path":
            value = args[k]
            if not re.fullmatch(r"[A-Za-z0-9_.:@-]+",value) or value in (".",".."):
                raise ValueError("Invalid route identifier.")
            path = path.replace("{"+k+"}",quote(value,safe=""))
        elif args.get(k) is not None:
            query[k] = args[k]
    with ExitStack() as stack:
        opts = {}
        if "filename" in args:
            file = attachment(args["filename"])
            opts["files"] = {"file":(file.name,stack.enter_context(file.open("rb")))}
        elif "body" in args:
            opts["json"] = args["body"]
        async with httpx.AsyncClient(base_url=URL,transport=transport,trust_env=False,timeout=1800,headers={"X-Manager":"1"}) as client:
            async with client.stream(method,path,params=query,**opts) as response:
                if response.status_code == 303:
                    return {"connected":response.headers.get("location")=="/#connected"}
                if response.is_error:
                    raise ValueError(f"Postroom HTTP {response.status_code}. Check inputs and local account status before retrying.")
                mime = response.headers.get("content-type","").split(";")[0]
                if path.startswith("/media/"):
                    result = dict(url=URL+path,mime=mime)
                    if int(response.headers.get("content-length",1048577))<=1048576:
                        result["base64"]=base64.b64encode(await response.aread()).decode()
                    return result
                await response.aread()
                return response.json() if mime=="application/json" else response.text


# Validate against the advertised schemas without echoing credentials in errors.
validators = {name: Draft202012Validator(route[0].inputSchema) for name, route in routes.items()}


@app.call_tool(validate_input=False)
async def call(name,arguments):
    if name not in validators or not validators[name].is_valid(arguments):
        raise ValueError("Check tool arguments and required confirmation.")
    try:
        result=await invoke(name,arguments)
    except httpx.HTTPError:
        raise ValueError("Check Postroom on port 8787. Verify delivery before retrying a write.") from None
    except (OSError, ValueError, RuntimeError):
        raise ValueError("Check the import filename, arguments and server response.") from None
    return [types.TextContent(type="text",text=result if isinstance(result,str) else json.dumps(result,ensure_ascii=False))]


async def main():
    async with stdio_server() as (reader,writer):
        await app.run(reader,writer,app.create_initialization_options())


if __name__=="__main__":
    asyncio.run(main())
