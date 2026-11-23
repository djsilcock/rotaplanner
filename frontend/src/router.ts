import { createRouter } from "@solidjs/router";
import { defineRoutes } from "@solidjs/router";
import { lazy } from "solid-js";
import { LocationTable, StaffTable } from "./pages/table";

export const Router = createRouter({
  routes: defineRoutes([
    { path: "/location", component: LocationTable },
    { path: "/staff", component: StaffTable },
  ]),
});

export const { paths } = Router;
