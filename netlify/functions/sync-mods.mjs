/**
 * 每天 20:00 UTC 触发一次 mods 索引同步。
 */
const OWNER = "ch-TinyBook";
const REPO = "BML-MdtResourceLibrary";
const BRANCH = "main";

export const config = { schedule: "0 20 * * *" };

export default async function handler() {
  const token = process.env.GITHUB_TOKEN;
  if (!token) {
    console.error("GITHUB_TOKEN 未设置（Site settings → Environment variables）");
    return;
  }

  const url = `https://api.github.com/repos/${OWNER}/${REPO}/actions/workflows/update-mods.yml/dispatches`;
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

  console.log(`dispatch update-mods.yml -> ${res.status}`);
  if (!res.ok) {
    console.error(await res.text());
  }
}
