const express = require("express");
const bcrypt = require("bcryptjs");
const { getDb, getObjectId } = require("./database");

function normalizeEmail(email) {
  return String(email || "").trim().toLowerCase();
}

function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

function safeUser(doc) {
  if (!doc) return null;
  return {
    id: String(doc._id),
    name: doc.name || doc.username || "",
    email: doc.email,
    role: doc.role || "user",
    avatar: doc.avatar || null,
    status: doc.status || (doc.isBlocked ? "blocked" : "active"),
    created_at: doc.created_at || doc.createdAt || null,
    last_login: doc.last_login || doc.lastLogin || null,
  };
}

function requireAuth(req, res, next) {
  if (!req.session.userId) {
    return res.status(401).json({ ok: false, message: "Not authenticated" });
  }
  return next();
}

function buildRoutes(gestureController, adminEmails) {
  const router = express.Router();

  router.post("/auth/register", async (req, res) => {
    try {
      const db = getDb();
      const name = String(req.body.name || req.body.username || "").trim();
      const email = normalizeEmail(req.body.email);
      const password = String(req.body.password || "");
      const confirmPassword = String(req.body.confirmPassword || "");
      const selectedRole = String(req.body.role || "user").toLowerCase();

      if (!name || !isValidEmail(email) || password.length < 6) {
        return res.status(400).json({ ok: false, message: "Invalid input. Enter valid name/email and password (min 6 chars)." });
      }
      if (password !== confirmPassword) {
        return res.status(400).json({ ok: false, message: "Password and confirm password do not match." });
      }
      if (selectedRole !== "user" && selectedRole !== "admin") {
        return res.status(400).json({ ok: false, message: "Invalid role selected." });
      }
      if (selectedRole === "admin" && !adminEmails.has(email)) {
        return res.status(403).json({ ok: false, message: "You are not authorized to register as admin." });
      }

      const exists = await db.collection("users").findOne({ $or: [{ email }, { name }, { username: name }] });
      if (exists) {
        return res.status(409).json({ ok: false, message: "Name or email already exists." });
      }

      const role = selectedRole === "admin" ? "admin" : "user";
      const passwordHash = await bcrypt.hash(password, 10);
      const now = new Date();

      await db.collection("users").insertOne({
        name,
        username: name, // kept for backward compatibility with previous frontend fields
        email,
        password: passwordHash,
        role,
        avatar: null,
        status: "active",
        created_at: now,
        last_login: null,
      });

      return res.json({ ok: true, message: "Registration successful. Please login." });
    } catch (err) {
      return res.status(500).json({ ok: false, message: "Registration failed.", error: err.message });
    }
  });

  router.post("/auth/login", async (req, res) => {
    try {
      const db = getDb();
      const email = normalizeEmail(req.body.email);
      const password = String(req.body.password || "");
      const remember = !!req.body.remember;
      const selectedRole = String(req.body.role || "user").toLowerCase();
      if (!isValidEmail(email)) {
        return res.status(400).json({ ok: false, message: "Invalid email format." });
      }
      if (selectedRole !== "user" && selectedRole !== "admin") {
        return res.status(400).json({ ok: false, message: "Invalid role selected." });
      }
      const user = await db.collection("users").findOne({ email });
      const ip = req.headers["x-forwarded-for"] || req.socket.remoteAddress || "";
      const userAgent = req.headers["user-agent"] || "";

      if (!user) {
        await db.collection("login_history").insertOne({
          email,
          status: "failed",
          reason: "User not found",
          ip,
          userAgent,
          timestamp: new Date(),
        });
        return res.status(401).json({ ok: false, message: "Invalid email or password." });
      }

      const status = user.status || (user.isBlocked ? "blocked" : "active");
      if (status !== "active") {
        await db.collection("login_history").insertOne({
          userId: user._id,
          email,
          status: "failed",
          reason: "Blocked user",
          ip,
          userAgent,
          timestamp: new Date(),
        });
        return res.status(403).json({ ok: false, message: "This account is blocked by admin." });
      }

      if (selectedRole === "admin" && !adminEmails.has(email)) {
        await db.collection("login_history").insertOne({
          userId: user._id,
          email,
          status: "failed",
          reason: "Unauthorized admin access",
          ip,
          userAgent,
          timestamp: new Date(),
        });
        return res.status(403).json({ ok: false, message: "Access Denied. You are not authorized to login as admin." });
      }

      const storedHash = user.password || user.passwordHash || "";
      const isValid = await bcrypt.compare(password, storedHash);
      if (!isValid) {
        await db.collection("login_history").insertOne({
          userId: user._id,
          email,
          status: "failed",
          reason: "Wrong password",
          ip,
          userAgent,
          timestamp: new Date(),
        });
        return res.status(401).json({ ok: false, message: "Invalid email or password." });
      }

      req.session.userId = String(user._id);
      req.session.role = selectedRole;
      req.session.remember = remember;

      if (remember) {
        req.session.cookie.maxAge = 1000 * 60 * 60 * 24 * 14;
      } else {
        req.session.cookie.expires = false;
      }

      await db.collection("users").updateOne(
        { _id: user._id },
        { $set: { role: selectedRole, last_login: new Date() } }
      );
      await db.collection("login_history").insertOne({
        userId: user._id,
        email,
        status: "success",
        reason: "",
        ip,
        userAgent,
        timestamp: new Date(),
      });

      const redirectTo = selectedRole === "admin" ? "/admin-dashboard" : "/dashboard";
      return res.json({
        ok: true,
        message: "Login successful",
        user: safeUser({ ...user, role: selectedRole, last_login: new Date() }),
        redirectTo,
      });
    } catch (err) {
      return res.status(500).json({ ok: false, message: "Login failed.", error: err.message });
    }
  });

  router.post("/auth/forgot-password", async (req, res) => {
    const db = getDb();
    const email = normalizeEmail(req.body.email);
    await db.collection("login_history").insertOne({
      email,
      status: "password_reset_requested",
      reason: "",
      ip: req.headers["x-forwarded-for"] || req.socket.remoteAddress || "",
      userAgent: req.headers["user-agent"] || "",
      timestamp: new Date(),
    });
    return res.json({ ok: true, message: "If the account exists, password reset instructions would be sent." });
  });

  router.post("/auth/logout", (req, res) => {
    req.session.destroy(() => {
      res.json({ ok: true, message: "Logged out" });
    });
  });

  router.get("/auth/me", async (req, res) => {
    if (!req.session.userId) {
      return res.status(401).json({ ok: false, message: "Not logged in" });
    }
    const db = getDb();
    const userId = getObjectId(req.session.userId);
    if (!userId) return res.status(401).json({ ok: false, message: "Invalid session" });
    const user = await db.collection("users").findOne({ _id: userId });
    if (!user) return res.status(401).json({ ok: false, message: "User not found" });
    return res.json({ ok: true, user: safeUser(user) });
  });

  router.get("/auth/history", requireAuth, async (req, res) => {
    const db = getDb();
    const userId = getObjectId(req.session.userId);
    const rows = await db
      .collection("login_history")
      .find({ userId })
      .sort({ timestamp: -1 })
      .limit(30)
      .toArray();
    return res.json({ ok: true, history: rows });
  });

  router.post("/gesture/start", requireAuth, async (req, res) => {
    const result = gestureController.start(req.session.userId, {
      mode: String(req.body.mode || "background").toLowerCase(),
    });
    return res.status(result.statusCode || (result.ok ? 200 : 400)).json(result);
  });

  router.post("/gesture/stop", requireAuth, async (req, res) => {
    const result = gestureController.stop(req.session.userId);
    return res.status(result.statusCode || (result.ok ? 200 : 400)).json(result);
  });

  router.get("/gesture/status", requireAuth, async (_req, res) => {
    return res.json({ ok: true, status: gestureController.status() });
  });

  router.post("/gesture/mode", requireAuth, async (req, res) => {
    const result = gestureController.setCameraMode(String(req.body.mode || "background").toLowerCase());
    return res.status(result.statusCode || (result.ok ? 200 : 400)).json(result);
  });

  router.get("/gesture/preview-frame", requireAuth, async (_req, res) => {
    const frame = gestureController.getPreviewFrame();
    if (!frame) {
      return res.status(404).json({ ok: false, message: "Preview frame unavailable." });
    }
    res.setHeader("Content-Type", "image/jpeg");
    res.setHeader("Cache-Control", "no-store");
    return res.send(frame);
  });

  router.get("/gesture/history", requireAuth, async (req, res) => {
    const db = getDb();
    if (!req.session.userId) return res.status(400).json({ ok: false, message: "Invalid user id" });

    const page = Math.max(1, Number(req.query.page || 1));
    const limit = Math.min(50, Math.max(1, Number(req.query.limit || 10)));
    const skip = (page - 1) * limit;

    const filter = { userId: req.session.userId };
    const [records, total] = await Promise.all([
      db.collection("pc_control_history").find(filter).sort({ endedAt: -1, startedAt: -1 }).skip(skip).limit(limit).toArray(),
      db.collection("pc_control_history").countDocuments(filter),
    ]);

    return res.json({
      ok: true,
      records,
      page,
      limit,
      total,
      totalPages: Math.max(1, Math.ceil(total / limit)),
    });
  });

  router.post("/gesture/history/clear", requireAuth, async (req, res) => {
    const db = getDb();
    await db.collection("pc_control_history").deleteMany({ userId: req.session.userId });
    return res.json({ ok: true, message: "History cleared." });
  });

  router.get("/admin/stats", requireAuth, async (req, res) => {
    if (req.session.role !== "admin") return res.status(403).json({ ok: false, message: "Admin only" });
    const db = getDb();

    const totalUsers = await db.collection("users").countDocuments();
    const activeSince = new Date(Date.now() - 1000 * 60 * 30);
    const activeUsers = await db.collection("users").countDocuments({
      $or: [{ last_login: { $gte: activeSince } }, { lastLogin: { $gte: activeSince } }],
    });
    const successfulLogins = await db.collection("login_history").countDocuments({ status: "success" });
    const failedLogins = await db.collection("login_history").countDocuments({ status: "failed" });
    const totalPcControlSessions = await db.collection("pc_control_history").countDocuments();

    return res.json({
      ok: true,
      stats: {
        totalUsers,
        activeUsers,
        successfulLogins,
        failedLogins,
        totalPcControlSessions,
      },
    });
  });

  router.get("/admin/users", requireAuth, async (req, res) => {
    if (req.session.role !== "admin") return res.status(403).json({ ok: false, message: "Admin only" });
    const db = getDb();
    const q = String(req.query.q || "").trim();
    const filter = q
      ? { $or: [{ name: { $regex: q, $options: "i" } }, { username: { $regex: q, $options: "i" } }, { email: { $regex: q, $options: "i" } }] }
      : {};
    const users = await db.collection("users").find(filter).sort({ created_at: -1 }).toArray();
    return res.json({ ok: true, users: users.map(safeUser) });
  });

  router.post("/admin/users/:id/block-toggle", requireAuth, async (req, res) => {
    if (req.session.role !== "admin") return res.status(403).json({ ok: false, message: "Admin only" });
    const db = getDb();
    const userId = getObjectId(req.params.id);
    if (!userId) return res.status(400).json({ ok: false, message: "Invalid user id" });
    const user = await db.collection("users").findOne({ _id: userId });
    if (!user) return res.status(404).json({ ok: false, message: "User not found" });
    const currentStatus = user.status || (user.isBlocked ? "blocked" : "active");
    const newStatus = currentStatus === "active" ? "blocked" : "active";
    await db.collection("users").updateOne(
      { _id: userId },
      { $set: { status: newStatus, isBlocked: newStatus === "blocked" } }
    );
    return res.json({ ok: true, message: newStatus === "blocked" ? "User blocked" : "User unblocked" });
  });

  router.post("/admin/users/:id/delete", requireAuth, async (req, res) => {
    if (req.session.role !== "admin") return res.status(403).json({ ok: false, message: "Admin only" });
    const db = getDb();
    const userId = getObjectId(req.params.id);
    if (!userId) return res.status(400).json({ ok: false, message: "Invalid user id" });
    if (String(userId) === req.session.userId) {
      return res.status(400).json({ ok: false, message: "You cannot delete your own account" });
    }
    await db.collection("users").deleteOne({ _id: userId });
    return res.json({ ok: true, message: "User deleted" });
  });

  router.get("/admin/logs", requireAuth, async (req, res) => {
    if (req.session.role !== "admin") return res.status(403).json({ ok: false, message: "Admin only" });
    const db = getDb();
    const logs = await db.collection("login_history").find({}).sort({ timestamp: -1 }).limit(200).toArray();
    return res.json({ ok: true, logs });
  });

  router.get("/admin/pc-history", requireAuth, async (req, res) => {
    if (req.session.role !== "admin") return res.status(403).json({ ok: false, message: "Admin only" });
    const db = getDb();
    const page = Math.max(1, Number(req.query.page || 1));
    const limit = Math.min(100, Math.max(1, Number(req.query.limit || 20)));
    const skip = (page - 1) * limit;

    const [rows, total] = await Promise.all([
      db.collection("pc_control_history")
        .aggregate([
          { $sort: { endedAt: -1, startedAt: -1 } },
          { $skip: skip },
          { $limit: limit },
          {
            $addFields: {
              userObjectId: {
                $convert: { input: "$userId", to: "objectId", onError: null, onNull: null },
              },
            },
          },
          {
            $lookup: {
              from: "users",
              localField: "userObjectId",
              foreignField: "_id",
              as: "user",
            },
          },
          {
            $addFields: {
              userDoc: { $arrayElemAt: ["$user", 0] },
            },
          },
          {
            $project: {
              _id: 1,
              userId: 1,
              date: 1,
              startTime: 1,
              endTime: 1,
              duration: 1,
              startedAt: 1,
              endedAt: 1,
              userName: { $ifNull: ["$userDoc.name", "$userDoc.username"] },
              userEmail: "$userDoc.email",
            },
          },
        ])
        .toArray(),
      db.collection("pc_control_history").countDocuments(),
    ]);

    return res.json({
      ok: true,
      records: rows,
      page,
      limit,
      total,
      totalPages: Math.max(1, Math.ceil(total / limit)),
    });
  });

  router.post("/profile/update", requireAuth, async (req, res) => {
    const db = getDb();
    const userId = getObjectId(req.session.userId);
    const name = String(req.body.name || req.body.username || "").trim();
    const email = normalizeEmail(req.body.email);
    const avatar = req.body.avatar === null || req.body.avatar === undefined
      ? undefined
      : String(req.body.avatar || "").trim().slice(0, 120);
    if (!name || !isValidEmail(email)) {
      return res.status(400).json({ ok: false, message: "Name and a valid email are required." });
    }

    const conflict = await db.collection("users").findOne({
      _id: { $ne: userId },
      $or: [{ name }, { username: name }, { email }],
    });
    if (conflict) {
      return res.status(409).json({ ok: false, message: "Name or email already used by another account." });
    }

    const role = adminEmails.has(email) ? "admin" : "user";
    const updateFields = { name, username: name, email, role };
    if (avatar !== undefined) {
      updateFields.avatar = avatar || null;
    }
    await db.collection("users").updateOne({ _id: userId }, { $set: updateFields });
    req.session.role = role;
    return res.json({ ok: true, message: "Profile updated." });
  });

  return router;
}

module.exports = buildRoutes;
