<script setup>
import { onMounted, reactive, ref, watch } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import api from "../api/client";
import { state } from "../state";

const tasks = ref([]);
const dialogVisible = ref(false);
const editingTask = ref(null);
const bulkSubmitting = ref(false);

const filter = reactive({
  status: "",
  onlyReview: false,
});

const form = reactive({
  title: "",
  owner: "",
  owner_open_id: "",
  due_at: "",
  priority: "medium",
  status: "todo",
  notes: "",
});

const statusOptions = [
  { label: "草稿", value: "draft" },
  { label: "待办", value: "todo" },
  { label: "进行中", value: "in_progress" },
  { label: "阻塞", value: "blocked" },
  { label: "完成", value: "done" },
];

const statusLabelMap = {
  draft: "草稿",
  todo: "待办",
  in_progress: "进行中",
  blocked: "阻塞",
  done: "完成",
  ignored: "忽略",
};

function formatError(error, fallback) {
  return error?.response?.data?.detail || error?.message || fallback;
}

function getConfirmPayload(task) {
  return {
    action: "confirm",
    title: task.title,
    owner: task.owner || null,
    owner_open_id: task.owner_open_id || null,
    due_at: task.due_at || null,
    priority: task.priority,
    status: task.status === "draft" ? "todo" : task.status,
    dependency_ids: task.dependency_ids || [],
    dependency_titles: task.dependency_titles || [],
    notes: task.notes || null,
  };
}

async function loadTasks() {
  if (!state.activeProjectId) return;
  try {
    const params = {};
    if (filter.status) params.status = filter.status;
    if (filter.onlyReview) params.needs_review = true;
    const { data } = await api.get(`/projects/${state.activeProjectId}/tasks`, { params });
    tasks.value = data;
  } catch (error) {
    ElMessage.error(formatError(error, "加载任务失败"));
  }
}

function openDialog(task) {
  editingTask.value = task;
  Object.assign(form, {
    title: task.title,
    owner: task.owner || "",
    owner_open_id: task.owner_open_id || "",
    due_at: task.due_at ? task.due_at.slice(0, 16) : "",
    priority: task.priority,
    status: task.status === "draft" ? "todo" : task.status,
    notes: task.notes || "",
  });
  dialogVisible.value = true;
}

async function submitConfirm(action = "confirm") {
  if (!editingTask.value) return;
  try {
    await api.post(`/projects/${state.activeProjectId}/tasks/${editingTask.value.id}/confirm`, {
      action,
      title: form.title,
      owner: form.owner || null,
      owner_open_id: form.owner_open_id || null,
      due_at: form.due_at || null,
      priority: form.priority,
      status: form.status,
      notes: form.notes || null,
    });
    dialogVisible.value = false;
    ElMessage.success(action === "ignore" ? "已忽略任务" : "任务已确认");
    await loadTasks();
  } catch (error) {
    ElMessage.error(formatError(error, "提交任务处理结果失败"));
  }
}

async function bulkHandleCurrentTasks() {
  const pendingTasks = tasks.value.filter((task) => task.status === "draft" || task.needs_review);
  if (!pendingTasks.length) {
    ElMessage.info("当前筛选结果里没有待处理任务");
    return;
  }

  try {
    await ElMessageBox.confirm(
      `将一键确认当前列表中的 ${pendingTasks.length} 条待处理任务，是否继续？`,
      "一键处理",
      {
        type: "warning",
        confirmButtonText: "继续",
        cancelButtonText: "取消",
      },
    );
  } catch {
    return;
  }

  bulkSubmitting.value = true;
  try {
    await Promise.all(
      pendingTasks.map((task) =>
        api.post(`/projects/${state.activeProjectId}/tasks/${task.id}/confirm`, getConfirmPayload(task)),
      ),
    );
    ElMessage.success(`已一键处理 ${pendingTasks.length} 条任务`);
    await loadTasks();
  } catch (error) {
    ElMessage.error(formatError(error, "一键处理失败"));
  } finally {
    bulkSubmitting.value = false;
  }
}

watch(() => [state.activeProjectId, filter.status, filter.onlyReview], loadTasks, { deep: true });
onMounted(loadTasks);
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>任务确认</h2>
        <p>查看 Agent 抽出的任务，核对置信度和证据引用，并决定确认或忽略。</p>
      </div>

      <div class="inline-tools">
        <el-select v-model="filter.status" clearable placeholder="按状态筛选" style="width: 180px">
          <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-switch v-model="filter.onlyReview" active-text="只看低置信度" />
        <el-button type="primary" plain :loading="bulkSubmitting" @click="bulkHandleCurrentTasks">
          一键处理当前列表
        </el-button>
      </div>
    </div>

    <el-card>
      <el-table :data="tasks">
        <el-table-column prop="title" label="任务" min-width="280" show-overflow-tooltip />
        <el-table-column prop="owner" label="负责人" width="120" />
        <el-table-column prop="confidence" label="置信度" width="120">
          <template #default="{ row }">{{ row.confidence.toFixed(2) }}</template>
        </el-table-column>
        <el-table-column prop="needs_review" label="低置信度" width="110">
          <template #default="{ row }">
            <el-tag :type="row.needs_review ? 'warning' : 'success'">{{ row.needs_review ? "是" : "否" }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag effect="light">{{ statusLabelMap[row.status] || row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="证据引用" min-width="260">
          <template #default="{ row }">
            <div class="citation-list">
              <div v-for="item in row.evidence_refs" :key="`${item.source_item_id}-${item.locator}`">
                {{ item.locator }} {{ item.quote || "" }}
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column width="120" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link @click="openDialog(row)">处理</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="确认任务" width="560px">
      <el-form label-position="top">
        <el-form-item label="任务标题">
          <el-input v-model="form.title" />
        </el-form-item>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="负责人">
              <el-input v-model="form.owner" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="负责人 OpenID">
              <el-input v-model="form.owner_open_id" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="截止时间">
              <el-input v-model="form.due_at" placeholder="2026-04-18T18:00" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="优先级">
              <el-select v-model="form.priority">
                <el-option label="low" value="low" />
                <el-option label="medium" value="medium" />
                <el-option label="high" value="high" />
                <el-option label="critical" value="critical" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="确认后的状态">
          <el-select v-model="form.status">
            <el-option label="todo" value="todo" />
            <el-option label="in_progress" value="in_progress" />
            <el-option label="blocked" value="blocked" />
            <el-option label="done" value="done" />
          </el-select>
        </el-form-item>

        <el-form-item label="备注">
          <el-input v-model="form.notes" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="danger" plain @click="submitConfirm('ignore')">忽略</el-button>
        <el-button type="primary" @click="submitConfirm('confirm')">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>
