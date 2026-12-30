// Deliberately read only until a retention policy is approved.
import "dotenv/config";
import Database from "better-sqlite3";
const days = Number(process.env.RETENTION_DAYS);
if (
  !Number.isSafeInteger(days) ||
  days < 1 ||
  days > 36500 ||
  !process.env.DATABASE_URL?.startsWith("file:")
) {
  throw Error(
    "Set RETENTION_DAYS and DATABASE_URL. No retention policy is enabled by default.",
  );
}
const database = new Database(process.env.DATABASE_URL.slice(5), {
  readonly: true,
  fileMustExist: true,
});
try {
  const row = database
    .prepare(
      "SELECT COUNT(*) AS conversations FROM Conversation WHERE julianday(updatedAt)<julianday('now',?)",
    )
    .get("-" + days + " days");
  console.log("Dry run only", row);
} finally {
  database.close();
}
