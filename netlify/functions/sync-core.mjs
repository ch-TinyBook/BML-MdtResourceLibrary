/**
 * 每 10 分钟触发一次 mdtCore 同步。
 * 运行在 Netlify 的函数服务器上，不依赖本机、也不需要 POST 会员。
 */
const OWNER = "ch-TinyBook";
const REPO = "BML-MdtResourceLibrary";
const BRANCH = "main";

export const config = { schedule: "*/10 * * * *" };

export default async function handler() {
  const token = process.env.GITHUB_TOKEN;
  if (!token) {
    console.error("GITHUB_TOKEN 未设置（Site settings → Environment variables）");
    return;
  }

  const url = `https://api.github.com/repos/${OWNER}/${REPO}/actions/workflows/update-mdtcore.yml/dispatches`;
  const res = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "bml-mdt-netlify",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: BRANCH }),
  });

  console.log(`dispatch update-mdtcore.yml -> ${res.status}`);
  if (!res.ok) {
    console.error(await res.text());
  }
}
