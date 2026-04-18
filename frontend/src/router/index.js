import { createRouter, createWebHistory } from "vue-router";
import OverviewPage from "../pages/OverviewPage.vue";
import IngestPage from "../pages/IngestPage.vue";
import TasksPage from "../pages/TasksPage.vue";
import SyncPage from "../pages/SyncPage.vue";
import ReportsPage from "../pages/ReportsPage.vue";

const routes = [
  { path: "/", redirect: "/overview" },
  { path: "/overview", component: OverviewPage },
  { path: "/ingest", component: IngestPage },
  { path: "/tasks", component: TasksPage },
  { path: "/sync", component: SyncPage },
  { path: "/reports", component: ReportsPage },
];

export default createRouter({
  history: createWebHistory(),
  routes,
});
