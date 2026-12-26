import { request, restartAt } from "./api";

export async function logOut() {
  await request("/api/session/logout", { method: "POST" }).catch(() => null);
  sessionStorage.clear();
  restartAt("/login");
}
