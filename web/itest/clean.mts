import { prisma } from "@/lib/prisma";

await prisma.user.deleteMany({
  where: { email: { in: ["itest_a@test.local", "itest_b@test.local"] } },
});
console.log("cleaned itest users");
process.exit(0);
