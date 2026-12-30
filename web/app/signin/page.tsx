import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { AuthPanel } from "@/components/auth/AuthPanel";

export const runtime = "nodejs";

export default async function SignInPage() {
  const session = await auth();
  if (session?.user?.id) redirect("/");

  const googleEnabled = Boolean(
    process.env.AUTH_GOOGLE_ID && process.env.AUTH_GOOGLE_SECRET,
  );

  return (
    <div className="flex min-h-dvh items-center justify-center px-4 py-12">
      <AuthPanel googleEnabled={googleEnabled} />
    </div>
  );
}
