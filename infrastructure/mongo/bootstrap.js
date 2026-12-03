// Runs only against the Compose MongoDB service, never an arbitrary supplied URI.
const adminUri = `mongodb://owl_admin:${encodeURIComponent(process.env.MONGO_ROOT_PASSWORD)}`
  + '@mongodb:27017/admin?directConnection=true&serverSelectionTimeoutMS=1000';
let admin;
let ready = false;
for (let attempt = 0; attempt < 90; attempt++) {
  try {
    admin = new Mongo(adminUri).getDB('admin');
    const hello = admin.runCommand({ hello: 1 });
    if (!hello.setName) {
      const result = admin.runCommand({ replSetInitiate: {
        _id: 'owl-rs', members: [{ _id: 0, host: 'mongodb:27017' }],
      } });
      if (!result.ok && result.codeName !== 'AlreadyInitialized') {
        throw new Error('Replica initialization failed');
      }
    } else if (hello.setName !== 'owl-rs') {
      throw new Error('Unexpected replica set');
    } else if (hello.isWritablePrimary) {
      ready = true;
      break;
    }
  } catch (_) {
    // No credentials, connection strings or server error details in bootstrap logs.
  }
  sleep(1000);
}
if (!ready) {
  print('MongoDB replica set did not become writable; check credentials and replica configuration.');
  quit(1);
}
try {
  const database = process.env.MONGODB_DATABASE;
  const app = admin.getSiblingDB(database);
  if (!app.getUser('owl_app')) {
    app.createUser({ user: 'owl_app', pwd: process.env.MONGO_APP_PASSWORD,
      roles: [{ role: 'readWrite', db: database }, { role: 'dbAdmin', db: database }] });
  }
  // Detect changed environment credentials rather than silently starting a broken API.
  const appUri = `mongodb://owl_app:${encodeURIComponent(process.env.MONGO_APP_PASSWORD)}`
    + `@mongodb:27017/${encodeURIComponent(database)}?directConnection=true`;
  const appDb = new Mongo(appUri).getDB(database);
  appDb.getCollectionNames();
  print('MongoDB replica set and application user are ready.');
} catch (_) {
  print('Application user initialization failed; existing passwords are not automatically changed.');
  quit(1);
}
