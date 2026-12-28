// Runs the real relay (worker.js) for test_send_log.py. GitHub is a stand-in: no issue is made anywhere.
//   node relay_server.mjs path/to/worker.js [no-token]
import {readFileSync, writeFileSync, mkdtempSync} from "node:fs";
import {createServer} from "node:http";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";

const copy = join(mkdtempSync(join(tmpdir(), "relay-")), "worker.mjs");
writeFileSync(copy, readFileSync(process.argv[2]));
const worker = (await import(pathToFileURL(copy))).default;
const issues = [];
globalThis.caches = {default: {match: async () => undefined, put: async () => {}}};
globalThis.fetch = async (address, options) => {
  issues.push({address: String(address), ...JSON.parse(options.body)});
  return new Response(JSON.stringify({number: 41 + issues.length, html_url: "https://github.com/x/issues/42"}));
};
const counts = new Map();
const env = {REPOSITORY: "rmach89/ps5bato",
             LIMITS: {get: async k => counts.get(k) ?? null, put: async (k, v) => counts.set(k, v)}};
if (process.argv[3] !== "no-token") env.GITHUB_TOKEN = "test-token";

createServer(async (req, res) => {
  if (req.url === "/_issues") return res.end(JSON.stringify(issues));
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const reply = await worker.fetch(new Request("https://relay.test" + req.url, {
    method: req.method, headers: req.headers, body: chunks.length ? Buffer.concat(chunks) : undefined}),
    env, {waitUntil() {}});
  res.writeHead(reply.status, Object.fromEntries(reply.headers));
  res.end(Buffer.from(await reply.arrayBuffer()));
}).listen(0, "127.0.0.1", function () { console.log(this.address().port); });
