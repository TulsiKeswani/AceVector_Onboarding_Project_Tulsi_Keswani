// The project's everyday commands, the same on Windows, macOS and Linux.
// Use them as "npm run dev" or "make dev". It needs nothing installed beyond Node and Python.
import { spawn, spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const backend = join(root, "backend");
const frontend = join(root, "frontend");
const windows = process.platform === "win32";
const python = join(backend, ".venv", windows ? "Scripts/python.exe" : "bin/python");

const running = new Set();

function run(folder, command, ...args) {
  return new Promise((done, failed) => {
    const child = spawn(command, args, { cwd: folder, stdio: "inherit" });
    running.add(child);
    child.on("error", failed);
    child.on("exit", (code) => {
      running.delete(child);
      if (code === 0) done();
      else failed(new Error(`Stopped: ${[command, ...args].join(" ")}`));
    });
  });
}

function stop(child) {
  // Windows leaves the programs a program started running, unless the whole tree is stopped.
  if (windows) spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  else child.kill();
}

const py = (...args) => {
  if (!existsSync(python)) throw new Error("Run the setup command first: npm run setup");
  return run(backend, python, "-m", ...args);
};
// npm tells its scripts where it lives, which avoids needing a shell on Windows.
const npm = (...args) => run(frontend, process.execPath, process.env.npm_execpath, ...args);

/** Makes .env from the example with its own secret keys. An existing .env is never changed. */
function createEnv() {
  const file = join(root, ".env");
  if (existsSync(file)) return false;
  const own = readFileSync(join(root, ".env.example"), "utf8").replace(
    /^(JWT_SECRET|DOCUMENT_KEY)=.*$/gm,
    (_, name) => `${name}=${randomBytes(32).toString("hex")}`,
  );
  writeFileSync(file, own, { flag: "wx" });
  return true;
}

const tasks = {
  async setup() {
    if (!existsSync(python)) await run(backend, windows ? "python" : "python3", "-m", "venv", ".venv");
    await Promise.all([
      py("pip", "install", "--quiet", "--disable-pip-version-check", "-r", "requirements-dev.txt"),
      npm("ci", "--no-audit", "--no-fund"),
    ]);
    if (createEnv()) console.log("\nCreated .env. Next: open it and choose a DEMO_PASSWORD.");
  },
  async seed() {
    await py("alembic", "upgrade", "head");
    await py("app.seed");
  },
  async account() {
    await py("app.add_account");
  },
  async dev() {
    // If either one stops, stop both.
    await Promise.race([
      py("uvicorn", "app.main:create_app", "--factory", "--reload", "--port", "8000"),
      npm("run", "dev"),
    ]);
  },
  async test() {
    await py("pytest", "-q");
    await npm("test");
  },
  async lint() {
    await py("ruff", "check", ".");
    await py("ruff", "format", "--check", ".");
    await py("mypy");
    await npm("run", "lint");
    await npm("run", "typecheck");
  },
};

const task = tasks[process.argv[2]];
try {
  if (!task) throw new Error(`Choose one of: ${Object.keys(tasks).join(", ")}`);
  await task();
} catch (error) {
  console.error(`\n${error.message}`);
  process.exitCode = 1;
} finally {
  for (const child of running) stop(child);
}
