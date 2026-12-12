/**
 * Cloudflare Worker：定时触发 BML-MdtResourceLibrary 的 GitHub Actions。
 *
 * 背景：GitHub 自带的 schedule 对新仓库经常迟迟不触发，
 * 这里用 Workers 的 Cron Triggers 每 10 分钟调一次 workflow_dispatch。
 *
 * 两个定时：
 *   *\/10 * * * *   -> update-mdtcore.yml（10 分钟同步 releases）
 *   0 20 * * *     -> update-mods.yml（每天 UTC 20:00 同步 mod 索引）
 *
 * 环境变量/密钥：
 *   GITHUB_TOKEN   必填，fine-grained PAT，只给本仓库 Actions: Read and write
 *   OWNER/REPO     选填，默认 ch-TinyBook/BML-MdtResourceLibrary
 *   BRANCH         选填，默认 main
 *   TRIGGER_KEY    选填，设置后手动 HTTP 触发需要带 ?key=...
 */

const DEFAULT_OWNER = "ch-TinyBook";
const DEFAULT_REPO = "BML-MdtResourceLibrary";

const CRON_TO_WORKFLOW = {
  "*/10 * * * *": "update-mdtcore.yml",
  "0 20 * * *": "update-mods.yml",
};

const ALLOWED_WORKFLOWS = new Set(Object.values(CRON_TO_WORKFLOW));

async function dispatch(env, workflow) {
  if (!ALLOWED_WORKFLOWS.has(workflow)) {
    return { workflow, ok: false, status: 400, error: "未知 workflow" };
  }

  const owner = env.OWNER || DEFAULT_OWNER;
  const repo = env.REPO || DEFAULT_REPO;
  const branch = env.BRANCH || "main";
  const url = `https://api.github.com/repos/${owner}/${repo}/actions/workflows/${workflow}/dispatches`;

  const resp = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "bml-mdt-resource-trigger",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: branch }),
  });

  // 成功是 204，没有 body
  const text = resp.status === 204 ? "" : await resp.text();
  const result = { workflow, ok: resp.ok, status: resp.status, body: text.slice(0, 300) };
  console.log(JSON.stringify(result));
  return result;
}

export default {
  async scheduled(event, env, ctx) {
    const workflow = CRON_TO_WORKFLOW[event.cron];
    if (workflow) {
      ctx.waitUntil(dispatch(env, workflow));
    }

    // 兜底：两个 cron 在 20:00 同时命中时，确保 mods 一定被触发
    const t = new Date(event.scheduledTime);
    if (t.getUTCHours() === 20 && t.getUTCMinutes() === 0 && workflow !== "update-mods.yml") {
      ctx.waitUntil(dispatch(env, "update-mods.yml"));
    }
  },

  async fetch(request, env) {
    if (!env.GITHUB_TOKEN) {
      return new Response("GITHUB_TOKEN secret 未设置", { status: 500 });
    }

    const url = new URL(request.url);
    if (env.TRIGGER_KEY && url.searchParams.get("key") !== env.TRIGGER_KEY) {
      return new Response("forbidden", { status: 403 });
    }

    const single = url.searchParams.get("workflow");
    const workflows = single ? [single] : [...ALLOWED_WORKFLOWS];

    const results = [];
    for (const w of workflows) {
      results.push(await dispatch(env, w));
    }
    return new Response(JSON.stringify(results, null, 2), {
      headers: { "content-type": "application/json; charset=utf-8" },
    });
  },
};
