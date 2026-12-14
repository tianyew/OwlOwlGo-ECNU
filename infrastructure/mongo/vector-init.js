// Atlas Local runs this against its authenticated connection during first initialization.
const database = process.env.MONGODB_DATABASE || 'owlowlgo';
const app = db.getSiblingDB(database);
if (!app.getUser('owl_app')) {
  app.createUser({user: 'owl_app', pwd: process.env.MONGO_APP_PASSWORD,
    roles: [{role: 'readWrite', db: database}, {role: 'dbAdmin', db: database}]});
}
