import { DEMO_ENABLED } from "@/lib/session";

import LoginForm from "./LoginForm";

// Read SF_DEMO_ENABLED per request (runtime env), never baked in at build time.
export const dynamic = "force-dynamic";

export default function LoginPage() {
  return <LoginForm demoEnabled={DEMO_ENABLED} />;
}
