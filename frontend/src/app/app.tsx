import { RouterProvider } from "react-router-dom";

import { router } from "@/app/router";

/** Application root. Mounts the router and, later, global providers. */
export function App() {
  return <RouterProvider router={router} />;
}
