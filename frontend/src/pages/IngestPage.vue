<script setup>
import { onMounted, reactive, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import api from "../api/client";
import { state } from "../state";

const sources = ref([]);
const submitting = ref(false);
const jobStatus = ref(null);
const selectedFileName = ref("");
const fileInput = ref(null);

const form = reactive({
  source_type: "meeting_minutes",
  author: "",
  source_url: "",
  content: "",
});

async function loadSources() {
  if (!state.activeProjectId) return;
  try {
    const { data } = await api.get(`/projects/${state.activeProjectId}/sources`);
    sources.value = data;
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || "加载导入记录失败");
  }
}

async function pollJob(jobId) {
  jobStatus.value = { id: jobId, status: "queued" };
  const timer = setInterval(async () => {
    try {
      const { data } = await api.get(`/jobs/${jobId}`);
      jobStatus.value = data;
      if (["completed", "failed"].includes(data.status)) {
        clearInterval(timer);
        await loadSources();
        if (data.status === "completed") {
          ElMessage.success("抽取完成");
        } else {
          ElMessage.error(data.error_message || "抽取失败");
        }
      }
    } catch (error) {
      clearInterval(timer);
      ElMessage.error(error?.response?.data?.detail || "查询抽取状态失败");
    }
  }, 1200);
}

function resetSelectedFile() {
  selectedFileName.value = "";
  if (fileInput.value) {
    fileInput.value.value = "";
  }
}

function readTextFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("读取文本文件失败"));
    reader.readAsText(file, "utf-8");
  });
}

async function onFileChange(event) {
  const [file] = event.target.files || [];
  if (!file) return;

  const allowedTypes = [".txt", ".md", ".markdown", ".log", ".csv", ".json"];
  const fileName = file.name || "";
  const lowerName = fileName.toLowerCase();
  const matched = allowedTypes.some((suffix) => lowerName.endsWith(suffix));
  if (!matched) {
    resetSelectedFile();
    ElMessage.warning("目前只支持导入 .txt / .md / .log / .csv / .json 这类纯文本文件");
    return;
  }

  const maxBytes = 1024 * 1024 * 2;
  if (file.size > maxBytes) {
    resetSelectedFile();
    ElMessage.warning("单个文本文件请控制在 2MB 以内");
    return;
  }

  try {
    const text = await readTextFile(file);
    form.content = text;
    if (!form.source_url) {
      form.source_url = fileName;
    }
    selectedFileName.value = fileName;
    ElMessage.success("文本文件已载入，可以直接点击“导入并抽取”");
  } catch (error) {
    resetSelectedFile();
    ElMessage.error(error?.message || "读取文本文件失败");
  }
}

function clearImportedFile() {
  resetSelectedFile();
}

async function submit() {
  if (!form.content.trim()) {
    ElMessage.warning("请先输入内容或导入文本文件");
    return;
  }
  submitting.value = true;
  try {
    const { data: source } = await api.post(`/projects/${state.activeProjectId}/ingest`, form);
    const { data: job } = await api.post(`/projects/${state.activeProjectId}/tasks/extract`, {
      source_item_ids: [source.id],
      force_reprocess: true,
    });
    await loadSources();
    await pollJob(job.id);
    form.content = "";
    form.source_url = "";
    resetSelectedFile();
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || error?.message || "导入失败");
  } finally {
    submitting.value = false;
  }
}

watch(() => state.activeProjectId, loadSources);
onMounted(loadSources);
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>数据导入</h2>
        <p>支持粘贴文本，也支持导入纯文本文件，然后触发 Agent 抽取。</p>
      </div>
    </div>

    <el-row :gutter="16">
      <el-col :span="12">
        <el-card>
          <template #header>导入内容</template>
          <el-form label-position="top">
            <el-form-item label="来源类型">
              <el-select v-model="form.source_type">
                <el-option label="会议纪要" value="meeting_minutes" />
                <el-option label="飞书消息" value="feishu_im" />
                <el-option label="邮件正文" value="email_body" />
                <el-option label="需求摘要" value="prd_summary" />
              </el-select>
            </el-form-item>

            <el-form-item label="作者">
              <el-input v-model="form.author" placeholder="例如：张三" />
            </el-form-item>

            <el-form-item label="来源链接或文件名">
              <el-input v-model="form.source_url" placeholder="可选；导入文件后会自动填文件名" />
            </el-form-item>

            <el-form-item label="导入纯文本文件">
              <div class="upload-block">
                <input
                  ref="fileInput"
                  class="file-input"
                  type="file"
                  accept=".txt,.md,.markdown,.log,.csv,.json,text/plain,application/json"
                  @change="onFileChange"
                />
                <div class="upload-hint">
                  <span v-if="selectedFileName">已载入：{{ selectedFileName }}</span>
                  <span v-else>可选：选择一个 .txt / .md / .log / .csv / .json 纯文本文件</span>
                </div>
                <el-button v-if="selectedFileName" link type="primary" @click="clearImportedFile">
                  清除文件选择
                </el-button>
              </div>
            </el-form-item>

            <el-form-item label="正文">
              <el-input
                v-model="form.content"
                type="textarea"
                :rows="14"
                placeholder="粘贴会议纪要、飞书消息、邮件正文，或者先选择一个纯文本文件"
              />
            </el-form-item>

            <el-button type="primary" :loading="submitting" @click="submit">导入并抽取</el-button>
          </el-form>

          <el-alert
            v-if="jobStatus"
            class="top-gap"
            :title="`抽取任务 ${jobStatus.id}`"
            :description="`状态：${jobStatus.status}${jobStatus.error_message ? `，${jobStatus.error_message}` : ''}`"
            :type="jobStatus.status === 'failed' ? 'error' : 'info'"
            show-icon
          />
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card>
          <template #header>最近导入</template>
          <el-table :data="sources" size="small">
            <el-table-column prop="source_type" label="类型" width="120" />
            <el-table-column prop="author" label="作者" width="120" />
            <el-table-column prop="processing_status" label="状态" width="120" />
            <el-table-column prop="source_url" label="来源" width="180" show-overflow-tooltip />
            <el-table-column prop="content" label="内容" min-width="260" show-overflow-tooltip />
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.upload-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.file-input {
  display: block;
  width: 100%;
}

.upload-hint {
  color: #606266;
  font-size: 13px;
}
</style>
