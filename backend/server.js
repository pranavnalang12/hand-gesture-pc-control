const express = require("express");
const session = require("express-session");
const path = require("path");
const { spawn, exec } = require("child_process");
require("dotenv").config();

const { connectDatabase, getDb } = require("./database");
const buildRoutes = require("./routes");

const PORT = Number(process.env.PORT || 3000);
const MONGO_URI = process.env.MONGO_URI || "mongodb://127.0.0.1:27017";
const DB_NAME = process.env.MONGO_DB_NAME || "gesture_pc_control";
const SESSION_SECRET = process.env.SESSION_SECRET || "replace-with-strong-secret";
const PYTHON_BIN = process.env.PYTHON_BIN || "python";

let gestureProcess = null;
let activeGestureSession = null;
let latestPreviewFrame = null;
let cameraMode = "background";
let previewUpdatedAt = null;

function gestureStatus() {
  return {
    running: !!gestureProcess && gestureProcess.exitCode === null,
    pid: gestureProcess && gestureProcess.exitCode === null ? gestureProcess.pid : null,
    cameraMode,
    previewEnabled: cameraMode === "dashboard",
    previewAvailable: cameraMode === "dashboard" && !!latestPreviewFrame,
    previewUpdatedAt,
  };
}

function resetPreviewState() {
  latestPreviewFrame = null;
  cameraMode = "background";
  previewUpdatedAt = null;
}

function attachGestureOutputHandlers(child) {
  let stdoutBuffer = "";

  child.stdout.on("data", (chunk) => {
    stdoutBuffer += chunk.toString();
    const lines = stdoutBuffer.split(/\r?\n/);
    stdoutBuffer = lines.pop() || "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;

      try {
        const event = JSON.parse(trimmed);
        if (event.type === "ready") {
          cameraMode = event.mode || "background";
        } else if (event.type === "mode_state") {
          cameraMode = event.mode || "background";
          if (cameraMode !== "dashboard") {
            latestPreviewFrame = null;
            previewUpdatedAt = null;
          }
        } else if (event.type === "preview_frame" && event.image) {
          latestPreviewFrame = Buffer.from(event.image, "base64");
          previewUpdatedAt = new Date().toISOString();
        }
      } catch (err) {
        console.log(trimmed);
      }
    }
  });

  child.stderr.on("data", (chunk) => {
    process.stderr.write(chunk);
  });
}

function toDateString(date) {
  const yyyy = date.getFullYear();
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const dd = String(date.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

function toTimeString(date) {
  const hh = String(date.getHours()).padStart(2, "0");
  const mm = String(date.getMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

function getDurationMinutes(startedAt, endedAt) {
  const diffMs = Math.max(0, endedAt.getTime() - startedAt.getTime());
  return Math.max(1, Math.round(diffMs / 60000));
}

async function saveSessionRecord(session, endedAt) {
  try {
    const db = getDb();
    const durationMinutes = getDurationMinutes(session.startedAt, endedAt);
    await db.collection("pc_control_history").insertOne({
      userId: session.userId,
      date: toDateString(session.startedAt),
      startTime: toTimeString(session.startedAt),
      endTime: toTimeString(endedAt),
      duration: `${durationMinutes} minutes`,
      durationMinutes,
      startedAt: session.startedAt,
      endedAt,
      createdAt: new Date(),
    });
  } catch (err) {
    console.error("Failed to save PC control history:", err.message);
  }
}

function openBrowser(url) {
  const escaped = `"${url}"`;
  if (process.platform === "win32") {
    exec(`start "" ${escaped}`);
    return;
  }
  if (process.platform === "darwin") {
    exec(`open ${escaped}`);
    return;
  }
  exec(`xdg-open ${escaped}`);
}

function startGesture(userId, options = {}) {
  if (gestureStatus().running) {
    return { ok: false, message: "Gesture control already running." };
  }
  if (!userId) {
    return { ok: false, statusCode: 401, message: "User session missing." };
  }
  const scriptPath = path.join(__dirname, "..", "gesture", "gesture_control.py");
  cameraMode = ["background", "dashboard", "external"].includes(options.mode) ? options.mode : "background";
  latestPreviewFrame = null;
  previewUpdatedAt = null;
  activeGestureSession = { userId, startedAt: new Date() };
  gestureProcess = spawn(PYTHON_BIN, [scriptPath, `--mode=${cameraMode}`], {
    cwd: path.join(__dirname, ".."),
    stdio: ["pipe", "pipe", "pipe"],
  });
  attachGestureOutputHandlers(gestureProcess);

  gestureProcess.on("exit", async () => {
    const endedAt = new Date();
    const sessionToSave = activeGestureSession;
    activeGestureSession = null;
    gestureProcess = null;
    resetPreviewState();
    if (sessionToSave) {
      await saveSessionRecord(sessionToSave, endedAt);
    }
  });

  return { ok: true, message: "Camera started. Gesture detection active." };
}

function stopGesture(userId) {
  if (!gestureStatus().running) {
    return { ok: false, message: "Gesture control is not running." };
  }
  if (activeGestureSession && activeGestureSession.userId !== userId) {
    return { ok: false, statusCode: 403, message: "Only the owner can stop this control session." };
  }
  const sessionToSave = activeGestureSession;
  activeGestureSession = null;
  if (sessionToSave) {
    saveSessionRecord(sessionToSave, new Date());
  }
  if (gestureProcess.stdin && !gestureProcess.stdin.destroyed) {
    gestureProcess.stdin.write(`${JSON.stringify({ command: "stop" })}\n`);
  }
  gestureProcess.kill();
  gestureProcess = null;
  resetPreviewState();
  return { ok: true, message: "Gesture control stopped." };
}

function setCameraMode(mode) {
  cameraMode = ["background", "dashboard", "external"].includes(mode) ? mode : "background";
  if (cameraMode !== "dashboard") {
    latestPreviewFrame = null;
    previewUpdatedAt = null;
  }

  if (gestureStatus().running && gestureProcess.stdin && !gestureProcess.stdin.destroyed) {
    gestureProcess.stdin.write(`${JSON.stringify({ command: "mode", mode: cameraMode })}\n`);
  }

  return {
    ok: true,
    cameraMode,
    message:
      cameraMode === "dashboard"
        ? "Camera preview enabled in dashboard."
        : cameraMode === "external"
          ? "External camera window enabled."
          : "Background camera mode enabled.",
  };
}

function getPreviewFrame() {
  return latestPreviewFrame;
}

async function seedAdminData() {
  const db = getDb();
  await db.collection("admin_data").updateOne(
    { key: "system_profile" },
    {
      $setOnInsert: {
        key: "system_profile",
        title: "Hand Gesture PC Control System",
        createdAt: new Date(),
      },
    },
    { upsert: true }
  );
}

async function startServer() {
  await connectDatabase(MONGO_URI, DB_NAME);
  await seedAdminData();

  const app = express();
  const adminEmails = new Set(["pranav@gmail.com", "khushi@gmail.com"]);

  app.use(express.json());
  app.use(express.urlencoded({ extended: true }));
  app.use(
    session({
      secret: SESSION_SECRET,
      resave: false,
      saveUninitialized: false,
      cookie: {
        httpOnly: true,
        sameSite: "lax",
      },
    })
  );

  app.use(
    "/api",
    buildRoutes(
      {
        start: startGesture,
        stop: stopGesture,
        status: gestureStatus,
        setCameraMode,
        getPreviewFrame,
      },
      adminEmails
    )
  );

  const frontendDir = path.join(__dirname, "..", "frontend");
  app.use(express.static(frontendDir));

  app.get("/", (_req, res) => {
    res.redirect("/dashboard");
  });
  app.get("/landing", (_req, res) => res.sendFile(path.join(frontendDir, "index.html")));
  app.get("/login", (_req, res) => res.sendFile(path.join(frontendDir, "login.html")));
  app.get("/register", (_req, res) => res.sendFile(path.join(frontendDir, "register.html")));
  app.get("/forgot-password", (_req, res) => res.sendFile(path.join(frontendDir, "forgot_password.html")));
  app.get("/dashboard", (_req, res) => res.sendFile(path.join(frontendDir, "dashboard.html")));
  app.get("/history", (_req, res) => res.sendFile(path.join(frontendDir, "history.html")));
  app.get("/admin-dashboard", (_req, res) => res.sendFile(path.join(frontendDir, "admin-dashboard.html")));
  app.get("/profile", (_req, res) => res.sendFile(path.join(frontendDir, "profile.html")));
  app.get("/about", (_req, res) => res.sendFile(path.join(frontendDir, "about.html")));

  app.listen(PORT, async () => {
    const url = `http://localhost:${PORT}/dashboard`;
    console.log(`Server running on ${url}`);
    openBrowser(url);
  });
}

startServer().catch((err) => {
  console.error("Server failed to start:", err);
  process.exit(1);
});


