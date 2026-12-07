#!/usr/bin/env node
// Thin npm launcher for the Python MTS MCP server.
// No args -> run the MCP server on stdio ("serve"); otherwise pass through to the CLI.
"use strict";

const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const passthrough = process.argv.length > 2 ? process.argv.slice(2) : ["serve"];

function onPath(cmd) {
  const dirs = (process.env.PATH || "").split(path.delimiter);
  const exts =
    process.platform === "win32"
      ? (process.env.PATHEXT || ".EXE;.CMD;.BAT").split(";").map((e) => e.toLowerCase())
      : [""];
  for (const dir of dirs) {
    if (!dir) continue;
    for (const ext of exts) {
      const file = path.join(dir, cmd + ext);
      try {
        fs.accessSync(file, fs.constants.X_OK);
        return file;
      } catch {
        // keep looking
      }
    }
  }
  return null;
}

function pythonHasPackage(python) {
  const probe = spawnSync(python, ["-c", "import mts_mcp"], {
    stdio: "ignore",
    timeout: 15000,
  });
  return probe.status === 0;
}

function resolveRunner() {
  const script = onPath("mts-mcp");
  if (script) return { cmd: script, args: [] };

  for (const name of ["python3", "python"]) {
    const python = onPath(name);
    if (python && pythonHasPackage(python)) {
      return { cmd: python, args: ["-m", "mts_mcp.cli"] };
    }
  }

  const uvx = onPath("uvx");
  if (uvx) return { cmd: uvx, args: ["--from", "mts-mcp", "mts-mcp"] };

  return null;
}

const runner = resolveRunner();
if (!runner) {
  console.error(
    "mts-oba-mcp: could not find the MTS MCP Python runtime.\n" +
      "Install it first, for example:\n" +
      "  uv tool install mts-mcp\n" +
      "or\n" +
      "  pip install mts-mcp\n" +
      "Requires Python 3.10+."
  );
  process.exit(1);
}

const child = spawn(runner.cmd, [...runner.args, ...passthrough], { stdio: "inherit" });

child.on("error", (err) => {
  console.error(`mts-oba-mcp: failed to launch ${runner.cmd}: ${err.message}`);
  process.exit(1);
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
    return;
  }
  process.exit(code === null ? 1 : code);
});
