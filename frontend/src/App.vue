<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";
import {
  createProject,
  loadModelSettings,
  loadProjects,
  setActiveProject,
  state,
  updateModelSettings,
} from "./state";

const route = useRoute();
const projectDialogVisible = ref(false);
const settingsDialogVisible = ref(false);

const projectForm = reactive({
  name: "",
  description: "",
});

const settingsForm = reactive({
  active_provider: "qwen",
  active_model_name: "qwen-plus",
  active_api_base: "https://dashscope.aliyuncs.com/compatible-mode/v1",
  active_api_key: "",
  backup_provider: "doubao",
  backup_model_name: "doubao-1.5-pro-32k",
  backup_api_base: "https://ark.cn-beijing.volces.com/api/v3",
  backup_api_key: "",
});

const navItems = [
  { label: "项目概览", path: "/overview" },
  { label: "数据导入", path: "/ingest" },
  { label: "任务确认", path: "/tasks" },
  { label: "飞书同步", path: "/sync" },
  { label: "周报生成", path: "/reports" },
];

const activePath = computed(() => route.path);

async function bootstrap() {
  await Promise.all([loadProjects(), loadModelSettings()]);
  if (state.modelSettings) {
    Object.assign(settingsForm, {
      active_provider: state.modelSettings.active_provider,
      active_model_name: state.modelSettings.active_model_name,
      active_api_base: state.modelSettings.active_api_base,
      backup_provider: state.modelSettings.backup_provider,
      backup_model_name: state.modelSettings.backup_model_name,
      backup_api_base: state.modelSettings.backup_api_base,
    });
  }
}

async function submitProject() {
  if (!projectForm.name.trim()) return;
  await createProject(projectForm);
  projectDialogVisible.value = false;
  projectForm.name = "";
  projectForm.description = "";
}

async function submitModelSettings() {
  const saved = await updateModelSettings(settingsForm);
  Object.assign(settingsForm, {
    active_provider: saved.active_provider,
    active_model_name: saved.active_model_name,
    active_api_base: saved.active_api_base,
    backup_provider: saved.backup_provider,
    backup_model_name: saved.backup_model_name,
    backup_api_base: saved.backup_api_base,
    active_api_key: "",
    backup_api_key: "",
  });
  settingsDialogVisible.value = false;
}

onMounted(bootstrap);
</script>

<template>
  <el-container class="app-shell">
    <el-aside width="220px" class="sidebar">
      <div class="brand">
        <div class="brand-title">BytePMAgent</div>
      </div>
      <el-menu :default-active="activePath" router class="nav-menu">
        <el-menu-item v-for="item in navItems" :key="item.path" :index="item.path">
          {{ item.label }}
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="header">
        <div class="header-left">
          <span class="header-label">当前项目</span>
          <el-select
            :model-value="state.activeProjectId"
            filterable
            placeholder="选择项目"
            style="width: 220px"
            @change="setActiveProject"
          >
            <el-option
              v-for="project in state.projects"
              :key="project.id"
              :label="project.name"
              :value="project.id"
            />
          </el-select>
        </div>

        <div class="header-right">
          <el-tag type="success">主模型：{{ state.modelSettings?.active_provider || "qwen" }}</el-tag>
          <el-tag>备选：{{ state.modelSettings?.backup_provider || "doubao" }}</el-tag>
          <el-button @click="projectDialogVisible = true">新建项目</el-button>
          <el-button type="primary" plain @click="settingsDialogVisible = true">模型设置</el-button>
        </div>
      </el-header>

      <el-main class="page-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>

  <el-dialog v-model="projectDialogVisible" title="新建项目" width="420px">
    <el-form label-position="top">
      <el-form-item label="项目名称">
        <el-input v-model="projectForm.name" placeholder="例如：支付重构项目" />
      </el-form-item>
      <el-form-item label="项目说明">
        <el-input v-model="projectForm.description" type="textarea" :rows="3" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="projectDialogVisible = false">取消</el-button>
      <el-button type="primary" @click="submitProject">保存</el-button>
    </template>
  </el-dialog>

  <el-dialog v-model="settingsDialogVisible" title="模型设置" width="620px">
    <el-form label-position="top" class="model-form">
      <el-row :gutter="16">
        <el-col :span="12">
          <el-form-item label="主模型 Provider">
            <el-select v-model="settingsForm.active_provider">
              <el-option label="千问" value="qwen" />
              <el-option label="豆包" value="doubao" />
            </el-select>
          </el-form-item>
          <el-form-item label="主模型名称">
            <el-input v-model="settingsForm.active_model_name" />
          </el-form-item>
          <el-form-item label="主模型 API Base">
            <el-input v-model="settingsForm.active_api_base" />
          </el-form-item>
          <el-form-item label="主模型 API Key">
            <el-input
              v-model="settingsForm.active_api_key"
              type="password"
              show-password
              placeholder="留空则保持原值"
            />
          </el-form-item>
        </el-col>

        <el-col :span="12">
          <el-form-item label="备选 Provider">
            <el-select v-model="settingsForm.backup_provider">
              <el-option label="豆包" value="doubao" />
              <el-option label="千问" value="qwen" />
            </el-select>
          </el-form-item>
          <el-form-item label="备选模型名称">
            <el-input v-model="settingsForm.backup_model_name" />
          </el-form-item>
          <el-form-item label="备选 API Base">
            <el-input v-model="settingsForm.backup_api_base" />
          </el-form-item>
          <el-form-item label="备选 API Key">
            <el-input
              v-model="settingsForm.backup_api_key"
              type="password"
              show-password
              placeholder="留空则保持原值"
            />
          </el-form-item>
        </el-col>
      </el-row>
    </el-form>
    <template #footer>
      <el-button @click="settingsDialogVisible = false">取消</el-button>
      <el-button type="primary" @click="submitModelSettings">保存</el-button>
    </template>
  </el-dialog>
</template>
