import { reactive } from "vue";
import api from "./api/client";

export const state = reactive({
  projects: [],
  activeProjectId: localStorage.getItem("byte-pm-active-project") || "demo-project",
  modelSettings: null,
  loadingProjects: false,
});

export async function loadProjects() {
  state.loadingProjects = true;
  try {
    const { data } = await api.get("/projects");
    state.projects = data;
    if (!state.projects.find((item) => item.id === state.activeProjectId) && state.projects[0]) {
      state.activeProjectId = state.projects[0].id;
      localStorage.setItem("byte-pm-active-project", state.activeProjectId);
    }
  } finally {
    state.loadingProjects = false;
  }
}

export async function createProject(payload) {
  const { data } = await api.post("/projects", payload);
  await loadProjects();
  state.activeProjectId = data.id;
  localStorage.setItem("byte-pm-active-project", data.id);
  return data;
}

export async function loadModelSettings() {
  const { data } = await api.get("/settings/model");
  state.modelSettings = data;
  return data;
}

export async function updateModelSettings(payload) {
  const { data } = await api.put("/settings/model", payload);
  state.modelSettings = data;
  return data;
}

export function setActiveProject(projectId) {
  state.activeProjectId = projectId;
  localStorage.setItem("byte-pm-active-project", projectId);
}
