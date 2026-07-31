import { prisma } from "@/lib/prisma";
import { hashPassword } from "@/lib/password";

const PW = "Test-passphrase-123!";
for (const email of ["itest_a@test.local", "itest_b@test.local"]) {
  const passwordHash = await hashPassword(PW);
  await prisma.user.upsert({
    where: { email },
    update: { passwordHash },
    create: { email, passwordHash },
  });
}
console.log("seeded itest users");
process.exit(0);
