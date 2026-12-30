// Account planning and review. Draft creation never calls /bulk.
const flowId = () => {
  if (!scope()) throw Error("Choose a connected account.");
  return encodeURIComponent(scope());
};
window.loadBrands = async () => {
  try {
    brandPrefs = (await api("/profiles")) || {};
  } catch {
    return;
  }
  const pick = $("workspace"),
    prev = pick.value;
  pick.innerHTML =
    option("", "All brands") +
    [
      ...new Set(
        Object.values(brandPrefs)
          .map((x) => x.brand)
          .filter(Boolean),
      ),
    ]
      .map((b) => option(b, b))
      .join("");
  if ([...pick.options].some((o) => o.value === prev)) pick.value = prev;
};
$("workspace").onchange = () => {
  if ([...selected.keys()].some((id) => !inBrand(id))) {
    if (!confirm("Clear the current composer to switch brands?")) {
      $("workspace").value = "";
      return;
    }
    clearEditor();
  }
  render();
  draw();
};
function composerAction(id, fn) {
  $(id).onclick = async () => {
    const reportTask = taskFeedback($(id));
    try {
      if (!selected.size) throw Error("Choose accounts first.");
      await fn();
      render();
    } catch (e) {
      reportTask(e.message, "error");
    }
  };
}
composerAction("insertTags", async () => {
  for (const [id, d] of selected) {
    if (tab && tab !== id) continue;
    const tags = brandPrefs[id]?.tags;
    if (tags) {
      d.hashtags = [
        ...new Set(
          (payload(id).hashtags + " " + tags).split(/[,\s]+/).filter(Boolean),
        ),
      ].join(" ");
      d.consent = false;
    }
  }
});
composerAction("bestSlot", async () => {
  const notes = [];
  for (const [id, d] of selected) {
    const result = await api(
      "/slots/" +
        encodeURIComponent(id) +
        "?start=" +
        Math.ceil(Date.now() / 1000 + 120),
    );
    d.date = local(new Date(result.times[0] * 1000));
    d.consent = false;
    notes.push(
      acc(id).name +
        " · " +
        fmt(result.times[0]) +
        " · " +
        (result.samples
          ? result.samples + " measured posts"
          : "fallback · no history"),
    );
  }
  $("slotNote").textContent = notes.join(" / ");
});
$("jobs").addEventListener("dragstart", (e) => {
  const card = e.target.closest("[draggable=true][data-move]");
  if (card) e.dataTransfer.setData("application/postroom", card.dataset.move);
});
$("days").ondragover = (e) => {
  if (e.target.closest("[data-day]")) e.preventDefault();
};
$("days").ondrop = async (e) => {
  e.preventDefault();
  const day = e.target.closest("[data-day]")?.dataset.day,
    j = rows.find(
      (x) => x.id === e.dataTransfer.getData("application/postroom"),
    );
  if (!day || !j || j.state !== "scheduled") return;
  const when = Date.parse(day + local(new Date(j.due * 1000)).slice(10)) / 1000;
  if (!confirm("Move " + j.label + " to " + fmt(when) + "?")) return;
  try {
    await api("/jobs/" + encodeURIComponent(j.id) + "?when=" + when, {
      method: "POST",
    });
    focusDay = day;
    await refresh(true);
  } catch (err) {
    taskError($("days"), err.message);
  }
};
const imageCover = (a) =>
  (a.via === "direct" && ["youtube", "linkedin"].includes(a.platform)) ||
  (a.via === "zernio" &&
    ["youtube", "linkedin", "facebook"].includes(a.platform));
const timedCover = (a) =>
  (a.via === "direct" && a.platform === "tiktok") ||
  (a.via === "composio" && a.platform === "instagram");
let covers = [];
function coverChoice(a, t, attr) {
  if (imageCover(a))
    return (
      (a.via === "zernio"
        ? "<small>Experimental Zernio cover. Check provider support before selecting.</small>"
        : "") +
      "<label>Custom cover<select " +
      attr +
      '="cover">' +
      option("", "Platform default") +
      (t.cover && !covers.some((x) => x.id === t.cover)
        ? option(t.cover, "Selected image")
        : "") +
      covers.map((f) => option(f.id, f.name)).join("") +
      "</select></label>"
    );
  if (timedCover(a))
    return (
      '<label>Cover frame (ms)<input type="number" min="0" ' +
      attr +
      '="frame" value="' +
      esc(t.frame) +
      '" placeholder="Automatic"></label>'
    );
  return (
    "<small>Custom cover unavailable via " +
    esc(a.via) +
    ". Apply manually.</small>"
  );
}
window.drawCoverTargets = () => {
  const el = $("coverTargets");
  el.innerHTML = "";
  $("sharedCover").hidden = true;
  $("allCover").hidden = true;
  for (const [id, d] of selected) {
    const a = acc(id);
    if (
      !a ||
      !files.some((f) => f.kind === "video" && !d.skip?.includes(f.id))
    ) {
      delete d.cover;
      delete d.frame;
      continue;
    }
    const box = document.createElement("div");
    box.innerHTML =
      "<b>" +
      esc(a.name + " · " + a.label) +
      "</b>" +
      coverChoice(a, d, "data-choice") +
      (imageCover(a)
        ? '<button type="button">Choose from library</button>'
        : "");
    const select = box.querySelector("select");
    if (select) {
      $("sharedCover").hidden = false;
      select.value = d.cover || "";
      if (d.cover) {
        const img = document.createElement("img");
        img.className = "chosenCover";
        img.alt = "Selected thumbnail";
        img.src = "/media/" + encodeURIComponent(d.cover);
        box.prepend(img);
      }
      box.querySelector("button").onclick = async () => {
        try {
          await getCovers();
          window.drawCoverTargets();
        } catch (e) {
          taskError(box, e.message);
        }
      };
    }
    box.onchange = (e) => {
      const k = e.target.dataset.choice;
      if (k) {
        d[k] =
          k === "frame"
            ? e.target.value === ""
              ? null
              : +e.target.value
            : e.target.value;
        d.consent = false;
        if (k === "cover") window.drawCoverTargets();
        preview();
      }
    };
    el.append(box);
  }
};
async function getCovers() {
  covers = (await api("/library")).filter(
    (x) => x.kind === "image" && x.size <= 2097152,
  );
}
function flowPreview(entry, a) {
  const { t, art, media } = entry;
  return (
    '<details class="flowPreview"><summary>Preview · ' +
    esc(a.label) +
    "</summary><strong>" +
    esc(a.name) +
    "</strong>" +
    media.map(fileView).join("") +
    '<div class="flowCopy">' +
    esc([t.title, message(t)].filter(Boolean).join("\n")) +
    "</div><small>Approximate layout</small></details>" +
    (media[0]?.kind === "video" ? coverChoice(a, t, "data-edit") : "") +
    (art
      ? '<a href="/media/' +
        encodeURIComponent(art.id) +
        '" download="thumbnail.jpg"><img alt="AI cover" src="/media/' +
        encodeURIComponent(art.id) +
        '">Download AI cover</a>'
      : "")
  );
}
$("folderInput").onchange = () => {
  const dt = new DataTransfer();
  for (const f of $("folderInput").files)
    if (/\.mp4$/i.test(f.name)) dt.items.add(f);
  taskFeedback($("folderInput"));
  if (!dt.files.length) return taskError($("folderInput"), "No MP4 files found.");
  $("bulkInput").files = dt.files;
  $("bulkInput").onchange();
  $("smartTime").checked = true;
};
bindTool("pilot", async (reportTask) => {
  $("smartTime").checked = true;
  $("compress").checked = true;
  await buildSeries("ai", reportTask);
});
async function enrich(entry, a, language, slots, i, n) {
  const t = entry.t,
    topic = [t.title, t.caption].filter(Boolean).join("\n");
  if ($("makeCover").checked && entry.media[0].kind === "video") {
    const art = (
      await aiPost("/creative", {
        action: "ai_cover",
        account: a.id,
        language,
        topic,
        headline: (t.title || t.caption.split("\n")[0]).slice(0, 90),
        shape: ["youtube", "linkedin"].includes(a.platform)
          ? "wide"
          : "vertical",
      })
    ).files[0];
    entry.art = art;
    if (a.via !== "zernio" && imageCover(a) && art.size <= 2097152) {
      t.cover = art.id;
      covers.push(art);
    }
  }
  if (
    $("makeSlides").checked &&
    ["linkedin", "instagram"].includes(a.platform)
  ) {
    const pdf = a.platform === "linkedin";
    const media = (
      await aiPost("/creative", {
        action: "carousel",
        account: a.id,
        language,
        topic,
        pdf,
      })
    ).files;
    const when =
      slots.length === 2 * n && $("smartTime").checked
        ? slots[2 * i + 1]
        : (
            await api(
              "/slots/" +
                encodeURIComponent(a.id) +
                "?start=" +
                (Math.max(...slots) + 86400),
            )
          ).times[0];
    if (!$("smartTime").checked) slots.push(when);
    prepared.push({
      batch: crypto.randomUUID(),
      info: entry.info,
      media,
      t: {
        ...t,
        when,
        cover: "",
        frame: null,
        files: media.map((f) => f.id),
        title: pdf ? (t.title || t.caption.split("\n")[0]).slice(0, 100) : "",
      },
    });
  }
}
const fields10 = {
  brand: "brandName",
  tags: "savedTags",
  goal: "goalNumber",
  gap: "minGap",
  cap: "dayCap",
  handle: "mentionName",
};
const flowPct = (x) => (x == null ? "Awaiting metrics" : x + "%");
const postLabel = (p) => p.title || p.caption.slice(0, 65) || fmt(p.due);
window.loadBrands();
async function loadFlow(name) {
  if (name === "community") return readInbox();
  if (name === "rescue") return readRecovery();
  const id = flowId();
  $("saveBook").disabled = true;
  $("winnerReview").hidden = true;
  const data = await api("/growth/" + id);
  if (id !== flowId()) return;

  $("saveBook").disabled = false;
  for (const [k, f] of Object.entries(fields10)) $(f).value = data.profile[k];
  $("weeklyAuto").checked = data.profile.weekly;
  $("monitorAuto").checked = data.profile.monitor;
  $("recycleAuto").checked = data.profile.recycle;
  $("winnerReview").hidden = !data.winner;
  const followers = data.followers.at(-1)?.total,
    goal = data.profile.goal;
  const weak = data.posts.filter(
    (p) => p.rate != null && p.rate < data.baseline * 0.7,
  );
  $("signals").textContent =
    (followers == null
      ? "Sync follower counts in Analytics."
      : followers +
        " followers" +
        (goal
          ? followers >= goal
            ? " · Goal reached!"
            : " · " + (goal - followers) + " to goal"
          : "")) +
    " · Median engagement per view " +
    flowPct(data.baseline) +
    " · " +
    weak.length +
    " posts below 70% of median. " +
    weak.slice(0, 5).map(postLabel).join(" / ");
  $("weekReport").textContent = data.reports
    .slice(0, 4)
    .map((x) => x.week + " · " + x.report)
    .join("\n\n");
  $("pairA").innerHTML = $("pairB").innerHTML = data.posts
    .map((p) => option(p.id, postLabel(p) + " · " + flowPct(p.rate)))
    .join("");
  $("pairB").selectedIndex = 1;
  const lookup = (id) => data.posts.find((p) => p.id === id);
  $("pairsList").innerHTML = data.pairs
    .map(
      (pair) =>
        "<p>" +
        esc(pair.kind) +
        " · " +
        [pair.a, pair.b]
          .map((id) => {
            const p = lookup(id);
            return p ? esc(postLabel(p)) + " " + flowPct(p.rate) : "Missing";
          })
          .join(" vs ") +
        "</p>",
    )
    .join("");
  $("rivalsList").innerHTML = data.rivals
    .map((r, i) => {
      const older = data.rivals
        .slice(i + 1)
        .find((x) => x.name === r.name && x.day < r.day);
      return (
        "<p>" +
        esc(r.name) +
        " · " +
        r.day +
        " · " +
        r.total +
        " followers · " +
        r.views +
        " views" +
        (older
          ? " · Change " +
            (r.total - older.total) +
            " followers, " +
            (r.views - older.views) +
            " views"
          : "") +
        "</p>"
      );
    })
    .join("");
}
bindTool("saveBook", async (reportTask) => {
  const body = {
    weekly: $("weeklyAuto").checked,
    monitor: $("monitorAuto").checked,
    recycle: $("recycleAuto").checked,
  };
  for (const [k, f] of Object.entries(fields10)) body[k] = $(f).value.trim();
  await aiPost("/profiles/" + flowId(), body);
  await window.loadBrands();
  reportTask("Account settings saved.");
});
bindTool("pairSave", async () => {
  await aiPost("/pairs/" + flowId(), {
    a: $("pairA").value,
    b: $("pairB").value,
    kind: $("pairType").value,
  });
  await loadFlow("growth");
});
bindTool("rivalSave", async () => {
  await aiPost("/rivals/" + flowId(), {
    name: $("rivalName").value,
    total: $("rivalTotal").value,
    views: $("rivalViews").value,
  });
  await loadFlow("growth");
});
bindTool("weekNow", async () => {
  await aiPost("/week/" + flowId(), {});
  await loadFlow("growth");
});
$("countryPick").innerHTML = "PK US GB IN CA AU AE SA DE FR BR JP"
  .split(" ")
  .map((x) => option(x, x))
  .join("");
bindTool("discoverNow", async () => {
  const results = await api(
    "/discover?region=" +
      $("countryPick").value +
      "&niche=" +
      encodeURIComponent($("niche").value),
  );
  $("topics").innerHTML = Object.entries(results)
    .map(
      ([source, items]) =>
        "<p>" +
        esc(source) +
        " · " +
        esc(
          items.slice(0, 20).join(" / ") || "No matches or feed unavailable",
        ) +
        "</p>",
    )
    .join("");
});
bindTool("evergreen", async () => {
  const id = flowId(),
    a = acc(scope()),
    data = await api("/growth/" + id),
    jobs = await api("/jobs");
  const picks = data.posts
    .filter(
      (p) =>
        p.rate != null &&
        p.rate > 0 &&
        p.rate >= data.baseline &&
        p.due < Date.now() / 1000 - 30 * 86400,
    )
    .sort((x, y) => y.rate - x.rate)
    .map((p) => jobs.find((j) => j.id === p.id))
    .filter(
      (j) =>
        j &&
        (!j.data.destination || j.data.destination === a.destination) &&
        j.data.files.length &&
        !jobs.some(
          (k) =>
            k.data.account === a.id &&
            k.due > j.due &&
            !["failed", "cancelled"].includes(k.state) &&
            k.data.files.some((f) => j.data.files.some((x) => x.id === f.id)),
        ),
    )
    .slice(0, 3);
  if (!picks.length) throw Error("No eligible measured media posts yet.");
  if (
    localStorage.getItem("postroom.series") &&
    !confirm("Replace the existing review?")
  )
    return;
  const times = (
    await api(
      "/slots/" +
        id +
        "?start=" +
        Math.ceil(Date.now() / 1000 + 3600) +
        "&n=" +
        picks.length,
    )
  ).times;
  const drafts = [],
    info = await creatorOptions(a);
  for (const [i, j] of picks.entries()) {
    const media = j.data.files,
      files = media.map((f) => f.id);
    const r = await aiPost("/writer", {
      accounts: [a.id],
      platforms: [a.platform],
      platform_copy: true,
      files,
      transcribe: true,
      language: $("language").value,
      context:
        "Fresh evergreen rewrite. Remove stale dates and promotions. Previous copy: " +
        j.data.text.slice(0, 700),
    });
    prepareStyles(r, !!j.data.title);
    const v = r.destinations[a.platform];
    drafts.push({
      batch: crypto.randomUUID(),
      media,
      info,
      t: {
        ...j.data,
        destination: a.destination,
        files,
        when: times[i],
        reuse: true,
        consent: false,
        first_comment: "",
        caption: j.data.title
          ? v.description
          : v.title + "\n\n" + v.description,
        title: j.data.title ? v.title : "",
        hashtags: v.tags.join(" "),
      },
    });
  }
  prepared = drafts;
  studioShortcut("planner");
  drawReview();
});

composerAction("sharedCover", async () => {
  await getCovers();
  setTimeout(() => {
    $("allCover").innerHTML =
      option("", "Choose a cover up to 2 MB") +
      covers.map((f) => option(f.id, f.name)).join("");
    $("allCover").hidden = false;
  }, 0);
});
$("allCover").onchange = () => {
  for (const [id, d] of selected)
    if (imageCover(acc(id))) d.cover = $("allCover").value;
  render();
};
bindTool("winnerReview", async () => {
  const a = acc(scope()),
    winner = (await api("/growth/" + flowId())).winner;
  if (!winner) return;
  const job = (await api("/jobs")).find(
    (j) => j.id === winner.job && j.data.account === a.id,
  );
  if (!job || (job.data.destination && job.data.destination !== a.destination))
    throw Error("Account changed. Refresh accounts.");
  if (
    localStorage.getItem("postroom.series") &&
    !confirm("Replace your current review?")
  )
    return;
  const media = job.data.files,
    info = await creatorOptions(a);
  prepared = [
    {
      batch: crypto.randomUUID(),
      info,
      media,
      t: {
        ...job.data,
        ...winner.draft,
        account: a.id,
        files: media.map((x) => x.id),
        destination: a.destination,
        consent: false,
        reuse: true,
        first_comment: "",
      },
    },
  ];
  studioShortcut("planner");
  drawReview();
});
async function readInbox() {
  const list = (await api("/inbox")).filter(
    (x) =>
      x.status !== "archived" &&
      inBrand(x.account) &&
      (!$("inFilter").value || x.kind === $("inFilter").value),
  );
  $("messages").innerHTML =
    list
      .map((x) => {
        const a = acc(x.account),
          can = x.linked && a && ["instagram", "facebook"].includes(a.platform);
        return (
          '<article class="flowCard" data-mid="' +
          esc(x.id) +
          '"><small>' +
          esc(a?.name || "Disconnected") +
          " · " +
          esc(x.kind) +
          " · " +
          esc(x.status) +
          "</small><p><b>" +
          esc(x.author) +
          "</b> " +
          esc(x.body) +
          "</p>" +
          (x.status === "new"
            ? '<textarea aria-label="Review reply" maxlength="2000"></textarea><div class="line"><button data-msg="draft">AI draft</button><button data-msg="copy">Copy</button>' +
              (can
                ? '<button data-msg="send">Approve &amp; reply</button>'
                : "<small>Reply manually on platform.</small>") +
              "</div>"
            : "") +
          '<button data-msg="archive">Archive</button></article>'
        );
      })
      .join("") || "No conversations here yet.";
}
bindTool("reloadInbox", readInbox);
$("inFilter").onchange = () => runTool($("inFilter"), readInbox);
bindTool("syncInbox", async (reportTask) => {
  const r = await aiPost("/collect/" + flowId(), {});
  await readInbox();
  reportTask(r.added + " new messages.");
});
bindTool("importMsg", async () => {
  await aiPost("/inbox/" + flowId(), {
    author: $("byUser").value,
    body: $("importText").value,
    kind: $("msgType").value,
  });
  $("importText").value = "";
  await readInbox();
});
$("messages").onclick = (e) => {
  const action = e.target.dataset.msg;
  if (!action) return;
  const card = e.target.closest("article"),
    box = card.querySelector("textarea"),
    text = box?.value.trim();
  runTool(e.target, async () => {
    if (action === "copy") return navigator.clipboard.writeText(text);
    if (
      action === "send" &&
      (!text ||
        !confirm(
          "Send this reply from " +
            card.querySelector("small").textContent +
            "?\n\n" +
            text,
        ))
    )
      return;
    const result = await aiPost(
      "/respond/" + card.dataset.mid + "/" + action,
      action === "send" ? { text, approved: true } : null,
    );
    if (action === "draft") box.value = result.reply || "";
    else await readInbox();
  });
};
function diagnosis(j) {
  const n = j.note || "";
  if (/401|403/.test(n))
    return "Verify delivery first. Reconnect and review posting permissions in Accounts.";
  if (/429/.test(n))
    return "Check delivery and wait for the provider quota to reset.";
  if (/413|415/.test(n))
    return "Check delivery. Optimize the file size and video format in Bulk planner.";
  if (j.state === "check" || /zernio/i.test(n))
    return "Check the destination and provider before retrying. Delivery is uncertain.";
  if (j.state === "missed")
    return "Select a future time and keep Postroom running.";
  if (/attachment|file|media/i.test(n))
    return "Replace missing media or optimize the video in Bulk planner.";
  if (/offline|network/i.test(n))
    return "Restore connectivity and choose another time.";
  return "Check the account, permissions and format in Accounts and Health.";
}
async function readRecovery() {
  const list = (await api("/jobs")).filter(
    (j) =>
      inBrand(j.data.account) &&
      ["failed", "check", "missed"].includes(j.state) &&
      !localStorage.getItem("resolved." + j.id),
  );
  $("failedList").innerHTML =
    list
      .map(
        (j) =>
          '<article class="flowCard"><b>' +
          esc(j.label + " · " + j.state) +
          "</b><p>" +
          esc(j.data.title || j.data.text.slice(0, 100)) +
          "</p><small>" +
          esc(j.note) +
          "</small><p>" +
          diagnosis(j) +
          '</p><button data-repair="' +
          esc(j.id) +
          '">Rebuild draft</button><button data-resolve="' +
          esc(j.id) +
          '">Dismiss here</button></article>',
      )
      .join("") || "No unresolved posts.";
  $("failedList").onclick = (e) => {
    const { repair, resolve } = e.target.dataset;
    if (resolve) {
      localStorage.setItem("resolved." + resolve, "1");
      return runTool(e.target, readRecovery);
    }
    if (
      repair &&
      confirm("Have you verified that this post is absent on the destination?")
    )
      runTool(e.target, () => recyclePost(list.find((j) => j.id === repair)));
  };
}
bindTool("retryLoad", readRecovery);


const menuToggle=document.getElementById('navToggle')
function setNavigation(open){
  menuToggle.setAttribute('aria-expanded',String(open))
}
menuToggle.onclick=()=>setNavigation(menuToggle.getAttribute('aria-expanded')==='false')
document.getElementById('mainNav').addEventListener('click',event=>{
  if(event.target.closest('button'))setNavigation(false)
})
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&menuToggle.getAttribute('aria-expanded')==='true'){
    setNavigation(false)
    menuToggle.focus()
  }
})

// A thumbnail references an existing Library item. Never add it as post media.
let shelfItems = [], shelfBusy = false;
function loadCoverShelf(items) {
  shelfItems = items;
  covers = items.filter(f => f.kind === "image" && f.size <= 2097152);
  $("coverQuery").value = "";
  $("videoSource").innerHTML = option("", "Select an MP4") +
    items.filter(f => f.kind === "video").map(f => option(f.id, f.name)).join("");
  selectCoverVideo();
}
function rememberCover(f) {
  if (f?.kind !== "image") return;
  shelfItems = [f, ...shelfItems.filter(item => item.id !== f.id)];
  if (f.size <= 2097152) covers = [f, ...covers.filter(item => item.id !== f.id)];
  $("coverQuery").value = "";
  drawCoverShelf();
}
function selectCoverVideo(keepVideo = false) {
  const target = selected.get(scope());
  const video = files.find(f => f.kind === "video" && !target?.skip?.includes(f.id));
  $("videoSource").value = video?.id || (keepVideo ? $("videoSource").value : "");
  $("coverResult").hidden = true;
  drawCoverShelf();
}
function drawCoverShelf() {
  const account = acc(scope()), expanded = !$("coverSearch").hidden;
  const current = selected.get(scope());
  const query = $("coverQuery").value.trim().toLowerCase();
  const images = shelfItems.filter(f => f.kind === "image" &&
    (!expanded || (f.name+" "+(f.folder||"")).toLowerCase().includes(query)));
  $("returnToPost").hidden = !current;
  $("coverHint").textContent = !account ? "Choose an account first." :
    timedCover(account) ? "This connection uses a video frame. Choose an image to create a separate video copy with a new opening frame." :
    imageCover(account) ? "Click an image up to 2 MB to set the selected video’s cover in Composer." :
    "This connection does not publish custom covers. Choose an image to preview and download.";
  $("coverGrid").innerHTML = images.slice(0, expanded ? images.length : 4).map(f =>
    '<button type="button" data-pick-cover="'+esc(f.id)+'" aria-pressed="'+(current?.cover===f.id)+'" title="'+esc(f.name)+'">'+
    '<img loading="lazy" alt="" src="/media/'+encodeURIComponent(f.id)+'"><span>'+esc(f.name)+'</span></button>'
  ).join("") || '<small>No matching images.</small>';
}
$("browseCovers").onclick = () => {
  const open = $("coverSearch").hidden;
  $("coverSearch").hidden = !open;
  $("browseCovers").setAttribute("aria-expanded", String(open));
  $("browseCovers").textContent = open ? "Show recent" : "Choose from Library";
  drawCoverShelf();
  if (open) $("coverQuery").focus();
};
$("coverQuery").oninput = drawCoverShelf;
$("videoSource").onchange = () => { $("coverResult").hidden = true; drawCoverShelf(); };
$("returnToPost").onclick = () => {
  tab = peek = scope();
  render();
  go("compose");
};
$("coverGrid").onclick = e => {
  const button = e.target.closest("[data-pick-cover]");
  if (button) useLibraryCover(shelfItems.find(f=>f.id===button.dataset.pickCover));
};
function addCoverAction(out, f) {
  const button = document.createElement("button");
  button.textContent = "Use as thumbnail";
  button.onclick = async () => {
    await useLibraryCover(f);
    $("coverResult").scrollIntoView?.({block:"nearest"});
  };
  out.append(button);
}
async function useLibraryCover(image) {
  if (!image || shelfBusy) return;
  const id = scope(), account = acc(id), video = shelfItems.find(f=>f.id===$("videoSource").value);
  const result = $("coverResult");
  function note(text,kind="success") {
    result.hidden = false;
    // Navigation clears transient messages. Keep the status region mounted.
    const message = document.createElement("div");
    message.className = "taskMessage";
    message.dataset.kind = kind;
    message.textContent = text;
    result.replaceChildren(message);
    const link = document.createElement("a");
    link.href = "/media/"+encodeURIComponent(image.id);
    link.download = image.name;
    link.textContent = "Download";
    message.append(link);
  }
  try {
    if (!account || account.problem) throw Error("Choose a connected account first.");
    if (!imageCover(account) && !timedCover(account))
      return note("Download this cover and apply it manually on "+account.label+".","info");
    if (!video) throw Error("Select a library video first, then click the thumbnail.");
    if (busy || posting) throw Error("Wait for Composer to finish.");
    if (imageCover(account) && image.size > 2097152) throw Error("Choose an image up to 2 MB.");
    const draft = selected.get(id);
    const active = files.filter(f=>!draft?.skip?.includes(f.id));
    if (active.length && (active.length !== 1 || active[0].id !== video.id))
      throw Error("The composer has different media. Choose its video or start a new post.");
    const frame = timedCover(account);
    const adding = frame || !files.some(f=>f.id===video.id);
    if (adding && files.length >= 10) throw Error("Composer already has ten attachments.");
    if (frame && !confirm("Create a copy for "+account.label+" with this image visible for the first 0.15 seconds? The original video stays in Library.")) return;
    shelfBusy = true;
    $("coverShelf").setAttribute("aria-busy","true");
    const originalBatch = batch, originalVersion = studioVersion;
    const attachmentState = () => JSON.stringify([files.map(f=>f.id), draft?.skip, draft?.cover, draft?.frame]);
    const originalState = attachmentState();
    const target = draft || {};
    if (!draft && account.platform === "tiktok" && account.via === "direct")
      target.info = await api("/creator/" + encodeURIComponent(id));
    let media = video;
    if (frame) {
      note("Creating the video copy locally…","progress");
      media = await aiPost("/cover-copy/"+encodeURIComponent(video.id)+"?image="+encodeURIComponent(image.id), {});
      if (page!=="studio" || tool!=="createTools" || id!==scope() || video.id!==$("videoSource").value ||
          batch!==originalBatch || selected.get(id)!==draft || busy || posting ||
          originalVersion!==studioVersion || originalState!==attachmentState())
        return note("Video copy saved in Library. Composer changed, so nothing was attached.","info");
      shelfItems.unshift(media);
      $("videoSource").add(new Option(media.name,media.id));
      $("videoSource").value = media.id;
    }
    // A new skip list disables inherited platform copy. Keep any existing AI text.
    function setSkipped(key, d, ids) {
      if (ids.length && !d.skip?.length) {
        const platform = acc(key)?.platform;
        const post = payload(key);
        if (base.platformCopy?.[platform]) {
          d.caption ??= post.caption;
          if (hasTitle(key)) d.title ??= post.title;
        }
        if (base.platformTags?.[platform]) d.hashtags ??= post.hashtags;
      }
      d.skip = ids;
    }
    if (adding) {
      if (frame && selected.size===1 && draft && files.length===1) files = [];
      for (const [key,d] of selected)
        if (key!==id) setSkipped(key,d,[...(d.skip||[]),media.id]);
      files.push(media);
    }
    setSkipped(id,target,files.filter(f=>f.id!==media.id).map(f=>f.id));
    target.cover = frame ? "" : image.id;
    target.frame = frame ? 0 : null;
    target.consent = false;
    selected.set(id,target);
    render();
    drawCoverShelf();
    note((frame?"Video copy with opening cover":"Thumbnail")+" set for "+account.name+" in Composer.");
  } catch (err) {
    note(err.message,"error");
  } finally {
    shelfBusy = false;
    $("coverShelf").removeAttribute("aria-busy");
  }
}
