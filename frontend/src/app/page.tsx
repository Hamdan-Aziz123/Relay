import { redirect } from "next/navigation";

/** Home: signed-in users land on the Overview (the proxy sends everyone else to Login). */
export default function Home() {
  redirect("/dashboard");
}
