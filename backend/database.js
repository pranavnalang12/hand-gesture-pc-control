const { MongoClient, ObjectId } = require("mongodb");

let client;
let db;

async function connectDatabase(mongoUri, dbName) {
  client = new MongoClient(mongoUri);
  await client.connect();
  db = client.db(dbName);

  await db.collection("users").createIndex({ email: 1 }, { unique: true });
  await db.collection("login_history").createIndex({ timestamp: -1 });
  await db.collection("pc_control_history").createIndex({ userId: 1, startedAt: -1 });
  await db.collection("admin_data").createIndex({ key: 1 }, { unique: true });

  return db;
}

function getDb() {
  if (!db) throw new Error("Database not initialized");
  return db;
}

function getObjectId(id) {
  try {
    return new ObjectId(id);
  } catch (_err) {
    return null;
  }
}

module.exports = {
  connectDatabase,
  getDb,
  getObjectId,
};
