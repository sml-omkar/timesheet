import { PGlite } from "@electric-sql/pglite";
import { PGLiteSocketServer } from "@electric-sql/pglite-socket";
import { writeFile, readFile, unlink } from "node:fs/promises";

const [dataDir, portText, marker] = process.argv.slice(2);
const db = await PGlite.create(dataDir);
const server = new PGLiteSocketServer({
  db, host: "127.0.0.1", port: Number(portText), maxConnections: 8
});
let closing = false;
async function close() {
  if (closing) return;
  closing = true;
  await server.stop();
  await db.close();
  try {
    const state = JSON.parse(await readFile(marker, "utf8"));
    if (state.pid === process.pid) await unlink(marker);
  } catch {}
}
process.stdin.resume();
process.stdin.on("end", () => close().then(() => process.exit(0)));
process.on("SIGTERM", () => close().then(() => process.exit(0)));
process.on("SIGINT", () => close().then(() => process.exit(0)));
try {
  await server.start();
  await writeFile(marker, JSON.stringify({ pid: process.pid, port: Number(portText) }));
} catch (error) {
  await db.close();
  throw error;
}
