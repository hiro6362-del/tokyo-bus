// のりおりバス用: Googleマップの短い共有リンク(maps.app.goo.gl)を緯度経度に変換する中継役。
// Cloudflare Workers に貼り付けて使う。のりおりバスのページからだけ呼べる。
const ALLOW_ORIGIN = "https://hiro6362-del.github.io";
const ALLOW_HOSTS = ["maps.app.goo.gl", "goo.gl"];

function cors(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "access-control-allow-origin": ALLOW_ORIGIN,
      "cache-control": "public, max-age=86400",
    },
  });
}

function parse(u) {
  let s = u;
  try { s = decodeURIComponent(u); } catch (e) {}
  const pats = [/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/, /@(-?\d+\.\d+),(-?\d+\.\d+)/, /[?&](?:q|ll|query|destination)=(-?\d+\.\d+),\s*(-?\d+\.\d+)/];
  let lat = null, lon = null;
  for (const re of pats) { const m = s.match(re); if (m) { lat = +m[1]; lon = +m[2]; break; } }
  const nm = s.match(/\/maps\/place\/([^/]+)/);
  const name = nm ? nm[1].replace(/\+/g, " ") : "";
  return { lat, lon, name };
}

export default {
  async fetch(request) {
    const target = new URL(request.url).searchParams.get("url") || "";
    let url;
    try { url = new URL(target); } catch (e) { return cors({ error: "bad url" }, 400); }
    if (!ALLOW_HOSTS.includes(url.hostname)) return cors({ error: "host not allowed" }, 400);
    // リダイレクトを最大5回たどって、座標の入った長いURLを探す
    let cur = url.toString();
    for (let i = 0; i < 5; i++) {
      const r = await fetch(cur, { redirect: "manual", headers: { "user-agent": "Mozilla/5.0" } });
      const loc = r.headers.get("location");
      if (!loc) break;
      cur = new URL(loc, cur).toString();
      const p = parse(cur);
      if (p.lat !== null) return cors({ ...p, url: cur });
    }
    const p = parse(cur);
    return cors({ ...p, url: cur }, p.lat !== null ? 200 : 404);
  },
};
