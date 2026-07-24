const byId = (id) => document.getElementById(id);

function formatBytes(value) {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) return "None installed";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let current = number;
  let unit = 0;
  while (current >= 1024 && unit < units.length - 1) {
    current /= 1024;
    unit += 1;
  }
  return `${current.toFixed(unit >= 3 ? 1 : 0)} ${units[unit]}`;
}

function setText(id, value, fallback = "—") {
  byId(id).textContent = value || fallback;
}

function render(data) {
  const state = data.state || "starting";
  const stateNode = byId("state");
  stateNode.textContent = state.replaceAll("_", " ").toUpperCase();
  stateNode.className = `pill ${state}`;
  setText("summary", data.message, "Starting.");
  setText("version", data.app_version ? `v${data.app_version}` : "");
  setText("kernel", data.kernel);
  setText("secure-boot", data.secure_boot);
  setText("gpu-bdf", data.gpu_bdf);
  setText("storage", data.data_root);
  setText("endpoint", data.ollama_endpoint);
  setText("ollama", data.ollama?.online ? "Online" : "Offline");

  const models = data.ollama?.models || [];
  if (models.length) {
    const size = models.reduce((sum, model) => sum + Number(model.size || 0), 0);
    setText("models", `${models.length} installed · ${formatBytes(size)}`);
  } else {
    setText("models", "None installed");
  }

  const gpu = data.gpu;
  if (gpu) {
    setText("gpu-name", gpu.name);
    setText("gpu-temp", `${gpu.temperature_c} °C`);
    setText(
      "gpu-memory",
      `${gpu.memory_used_mib} / ${gpu.memory_total_mib} MiB`
    );
    setText("gpu-util", `${gpu.utilization_percent}%`);
    setText("gpu-power", `${gpu.power_w} / ${gpu.power_limit_w} W`);
    setText("gpu-driver", gpu.driver_version);
  } else {
    ["gpu-name", "gpu-temp", "gpu-memory", "gpu-util", "gpu-power"].forEach(
      (id) => setText(id, "")
    );
    setText("gpu-driver", data.driver_version);
  }

  const updated = data.updated_at
    ? new Date(data.updated_at).toLocaleString()
    : "Waiting for first update";
  setText("updated", `Updated ${updated}`);
}

async function refresh() {
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    render(await response.json());
  } catch (error) {
    const node = byId("state");
    node.textContent = "OFFLINE";
    node.className = "pill error";
    setText("summary", `Status connection failed: ${error.message}`);
  }
}

refresh();
setInterval(refresh, 5000);
