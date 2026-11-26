import { api } from "../api/workbench.js";
import { errorText } from "../components/common/fields.js";
import { empty, pageHeading, section } from "../components/common/panel.js";
import { status } from "../components/common/status.js";
import { table } from "../components/common/table.js";
import { submit } from "../hooks/submit.js";
import { PackageStates } from "../constants/states.js";
import { el } from "../utils/dom.js";
import { download, time } from "../utils/format.js";

function canWrite(user) {
  return user?.role === "operator" || user?.role === "reviewer";
}

function packageStatus(pkg) {
  return el(
    "span",
    {class: `status package-state-${pkg.status}`, "data-testid": "package-status", "data-status": pkg.status},
    PackageStates[pkg.status] || pkg.status,
  );
}

function officialByRun(packages) {
  const map = new Map();
  for (const pkg of packages || []) {
    if (pkg.status === "issued") {
      for (const runId of pkg.run_ids || []) map.set(runId, pkg);
    }
  }
  return map;
}

function runCheckbox(run, checked, officialPackage, disabled = false) {
  const input = el("input", {type: "checkbox", name: "run_ids", value: String(run.id), "data-testid": "package-run-option"});
  input.checked = checked;
  if (disabled) input.disabled = true;
  return el("label", {
    class: "batch-option",
    "data-run-id": run.id,
    "data-status": run.status,
    "data-official-package-id": officialPackage?.id || null,
  },
    input,
    el("span", {class: "batch-option-line"},
      el("strong", {}, `批次 #${run.id}`),
      status(run.status),
      el("span", {class: "batch-option-title"}, run.case_title)),
    officialPackage ? el("small", {class: "state-failed"},
      `已归正式件 #${officialPackage.package_id ?? officialPackage.id}${officialPackage.package_code || officialPackage.code ? ` · ${officialPackage.package_code || officialPackage.code}` : ""}`) :
      el("small", {}, run.status === "done" ? "可核对并出证" : "可存入草稿，成功前不会出证"));
}

function signedNumber(value) {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value);
  const node = el("span", {class: `difference ${number > 0 ? "difference-positive" : number < 0 ? "difference-negative" : "difference-zero"}`},
    number > 0 ? `+${number}` : String(number));
  node.title = "差额方向：实测件数 − 估算件数";
  return node;
}

function numberText(value) {
  return value === null || value === undefined ? "—" : String(value);
}

function downloadButton(pkg) {
  const feedback = el("span", {class: "feedback inline-feedback", "data-testid": "download-error"});
  const button = el("button", {
    type: "button",
    class: "download-button",
    "data-testid": "package-download",
    onclick: async () => {
      button.disabled = true;
      feedback.textContent = "";
      try {
        const response = await api.packageExport(pkg.id);
        await download(response, `reconciliation-package-${pkg.code || pkg.id}.json`);
      } catch (error) {
        feedback.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    },
  }, "下载交接单 · 原对账包");
  return el("div", {class: "button-row"}, button, feedback);
}

function createPackageForm(runs, user, official = new Map()) {
  const feedback = errorText();
  const form = el("form", {id: "package-create-form", "data-testid": "package-create-form"},
    el("label", {class: "field"},
      el("span", {}, "对账包名称"),
      el("input", {name: "title", maxlength: 120, placeholder: "例如：11月26日交接班配重对账包"})),
    el("label", {class: "field"},
      el("span", {}, "交接备注（可选）"),
      el("textarea", {name: "note", maxlength: 500, rows: 2})),
    el("fieldset", {class: "batch-picker"},
      el("legend", {}, "选择执行批次；未完成或失败的批次也能选进草稿"),
      runs.length ? el("div", {class: "batch-options"},
        runs.map(run => runCheckbox(run, false, official.get(run.id) || null, !canWrite(user)))) :
        empty("暂无执行批次，请先在「批次与复检条件」中提交。")),
    feedback,
    el("button", {type: "submit", "data-testid": "save-package-draft", disabled: canWrite(user) ? null : true}, "保存草稿"));

  submit(form, async values => {
    const runIds = values.getAll("run_ids").map(Number);
    const created = await api.createPackage({
      title: values.get("title") || undefined,
      note: values.get("note") || undefined,
      run_ids: runIds,
    });
    location.hash = `packages/${created.id}`;
  });
  return form;
}

async function listPage(config, user) {
  const [packages, runs] = await Promise.all([api.packages(), api.runs()]);
  const official = officialByRun(packages);
  const createSection = section("建立交接班对账包", createPackageForm(runs, user, official));
  const rows = packages.map(pkg => [
    el("a", {href: `#packages/${pkg.id}`, "data-testid": `package-link-${pkg.id}`}, `#${pkg.id}`),
    el("div", {}, el("strong", {}, pkg.title), el("small", {}, pkg.code)),
    el("span", {"data-testid": "package-batch-count"}, String(pkg.run_ids?.length || 0)),
    packageStatus(pkg),
    pkg.created_by,
    time(pkg.created_at),
    time(pkg.issued_at),
    el("a", {class: "button quiet-link", href: `#packages/${pkg.id}`}, "核对 / 交接"),
  ]);
  const listSection = section("对账包列表", packages.length ?
    table(["编号", "名称", "批次", "状态", "创建人", "创建时间", "出证时间", "操作"], rows, "交接班对账包") :
    empty("还没有对账包。勾选几个执行批次，先保存为草稿。"));

  return el("div", {class: "page packages-page", "data-testid": "packages-page"},
    pageHeading("交接班对账包", "把几个执行批次并成一份对账包，按批次核对实测件数和两种估算的差额。未完成或失败的批次也能选进草稿，所选批次全部成功才出证。",
      el("a", {class: "button", href: "#packages/new", "data-testid": "new-package-button"}, "新建对账包")),
    createSection,
    listSection);
}

function batchTable(batch) {
  const rows = (batch.reconciliation_rows || []).map(row => [
    row["复检号"],
    row["重量档"],
    row["槽宽档"],
    numberText(row["实测件数"] ?? row["数据库实测"]),
    numberText(row["独立估算"]),
    signedNumber(row["独立估算差额"]),
    numberText(row["联合估算"]),
    signedNumber(row["联合估算差额"]),
    numberText(row["独立 Q-error"]),
    numberText(row["联合 Q-error"]),
  ]);
  return table(
    ["复检号", "重量档", "槽宽档", "实测件数", "独立估算", "独立估算差额", "联合估算", "联合估算差额", "独立 Q-error", "联合 Q-error"],
    rows,
    `批次 ${batch.id} 实测与估算差额`,
  );
}

function batchSummary(batch) {
  const totals = batch.totals || {};
  if (!batch.ready || !totals.check_count) return null;
  const metric = (label, value) => el("span", {class: "total-pill"}, `${label}：${numberText(value)}`);
  return el("div", {class: "total-row", "data-testid": "batch-totals"},
    el("strong", {}, `本批 ${totals.check_count} 项`),
    metric("实测合计", totals.actual_count),
    metric("独立估算合计", totals.independent_estimate),
    metric("独立差额", totals.independent_difference),
    metric("联合估算合计", totals.joint_estimate),
    metric("联合差额", totals.joint_difference),
    metric("独立绝对差合计", totals.independent_abs_difference),
    metric("联合绝对差合计", totals.joint_abs_difference));
}

function batchSection(batch) {
  const conflict = batch.locked_by_other ? batch.official_package : null;
  return el("section", {
    class: `panel batch-panel ${batch.ready ? "batch-ready" : "batch-blocked"}`,
    "data-testid": "package-batch",
    "data-run-id": batch.id,
    "data-status": batch.status,
  },
    el("div", {class: "batch-heading"},
      el("div", {},
        el("h3", {}, `批次 #${batch.id} · ${batch.case_title || "执行批次"}`),
        el("p", {}, `参数 ${batch.parameter ?? "—"} · 提交人 ${batch.actor ?? "—"} · `,
          el("a", {href: `#evidence/${batch.id}`}, "查看原证据"))),
      status(batch.status)),
    batch.problem ? el("p", {role: "alert", class: "feedback", "data-testid": "batch-problem"}, batch.problem.message) : null,
    conflict ? el("p", {role: "alert", class: "feedback conflict", "data-testid": "batch-conflict"},
      `该批次已归入正式件 #${conflict.package_id}${conflict.package_code ? `（${conflict.package_code}）` : ""}，不能再进入另一份正式件。`) : null,
    batch.ready ? el("div", {class: "stack"},
      batchSummary(batch),
      batch.reconciliation_rows?.length ? el("div", {class: "table-scroll-wrap"}, batchTable(batch)) : empty("此批次没有核对明细。"),
      batch.digest ? el("details", {}, el("summary", {}, "批次结果摘要"), el("code", {}, batch.digest)) : null) :
      empty("该批次尚未成功；草稿可以保留，但整包必须全部成功后才能出证。"));
}

function alertBlock(pkg, errorMessage) {
  const nodes = [];
  if (errorMessage) {
    nodes.push(el("div", {role: "alert", class: "panel alert-panel", "data-testid": "issue-error"},
      el("strong", {}, "暂时不能出证"), el("p", {}, errorMessage)));
  }
  if (pkg.problems?.length) {
    nodes.push(el("div", {role: "alert", class: "panel alert-panel warning-panel", "data-testid": "package-problems"},
      el("strong", {}, "存在未成功批次"),
      el("ul", {}, pkg.problems.map(problem => el("li", {}, `#${problem.run_id}：${problem.message}`)))));
  }
  if (pkg.conflicts?.length) {
    nodes.push(el("div", {role: "alert", class: "panel alert-panel conflict-panel", "data-testid": "package-conflicts"},
      el("strong", {}, "存在正式件占用冲突"),
      el("ul", {}, pkg.conflicts.map(item => el("li", {},
        `批次 #${item.run_id} 已归正式件 #${item.package_id}${item.package_code ? `（${item.package_code}）` : ""}`))),
      el("p", {}, "落选的包可换批；移除冲突批次后，其余批次仍可另行交接。"),
      el("a", {class: "button quiet-link", href: "#packages/new", "data-testid": "separate-handover"}, "用其余批次另行交接")));
  }
  return nodes.length ? el("div", {class: "alert-stack"}, nodes) : null;
}

function draftEditor(pkg, runs, user, onSaved) {
  if (!canWrite(user)) {
    return section("换批 / 选批", empty("当前为只读账号，可查看和下载，不能调整草稿或出证。"));
  }
  const selected = new Set(pkg.run_ids || []);
  const batchById = new Map((pkg.batches || []).map(batch => [batch.id, batch]));
  const feedback = errorText();
  const form = el("form", {id: `package-edit-form-${pkg.id}`, "data-testid": "package-edit-form"},
    el("fieldset", {class: "batch-picker"},
      el("legend", {}, "勾选批次；取消勾选即可移除或更换。未完成、失败批次也允许保留在草稿中。"),
      el("div", {class: "batch-options"}, runs.map(run =>
        runCheckbox(run, selected.has(run.id), batchById.get(run.id)?.official_package || null, false)))),
    feedback,
    el("div", {class: "button-row"},
      el("button", {type: "submit", "data-testid": "save-package-runs"}, "保存草稿"),
      el("button", {type: "submit", class: "quiet", "data-testid": "replace-package-runs"}, "完成换批")));

  submit(form, async values => {
    const runIds = values.getAll("run_ids").map(Number);
    await onSaved({run_ids: runIds});
  });

  const removeConflicts = el("button", {
    type: "button",
    class: "quiet",
    "data-testid": "remove-conflict-runs",
    onclick: async () => {
      const conflictIds = new Set((pkg.conflicts || []).map(item => item.run_id));
      await onSaved({run_ids: (pkg.run_ids || []).filter(runId => !conflictIds.has(runId))});
    },
  }, "移除被占用批次");

  return section("换批 / 选批", form, pkg.conflicts?.length ? removeConflicts : null);
}

function certificatePanel(pkg) {
  return section("正式件与恢复",
    el("div", {class: "signature", "data-testid": "package-certificate"},
      el("strong", {}, `已出证 · ${pkg.issued_by}`),
      el("p", {}, `出证时间：${time(pkg.issued_at)}`),
      el("p", {}, "出证中断后恢复，已出证的按原包下载；这份原始正式对账包不会改变。")),
    pkg.digest ? el("details", {open: true}, el("summary", {}, "正式包 SHA-256"), el("code", { "data-testid": "package-digest"}, pkg.digest)) : null,
    downloadButton(pkg));
}

function issuingPanel(pkg, user, onRecover) {
  if (!canWrite(user)) return section("出证恢复", empty("该包处于出证中断状态，请联系操作员或复核员恢复。"));
  const button = el("button", {type: "button", "data-testid": "recover-package", onclick: async () => {
    button.disabled = true;
    try { await onRecover(); } finally { button.disabled = false; }
  }}, "恢复出证状态");
  return section("出证恢复", el("p", {}, "出证中断后恢复：已有正式证书则按原包恢复；未出证的批次可以另行交接。"), button);
}

async function detailPage(config, user, route) {
  let pkg = await api.package(route.id);
  const runs = await api.runs();
  const root = el("div", {class: "page packages-page package-detail", "data-testid": "package-detail", "data-package-id": pkg.id});
  let errorMessage = "";

  async function save(changes) {
    pkg = await api.updatePackage(pkg.id, changes);
    errorMessage = "";
    paint();
  }

  async function issue() {
    const button = root.querySelector('[data-testid="issue-package"]');
    if (button) button.disabled = true;
    try {
      pkg = await api.issuePackage(pkg.id);
      errorMessage = "";
    } catch (error) {
      errorMessage = error.message;
      try { pkg = await api.package(pkg.id); } catch { /* keep current view */ }
    } finally {
      paint();
    }
  }

  async function recover() {
    pkg = await api.recoverPackage(pkg.id);
    errorMessage = "";
    paint();
  }

  function headingAction() {
    const actions = [el("a", {class: "button quiet-link", href: "#packages"}, "返回对账包列表")];
    if (pkg.status === "draft" && canWrite(user)) {
      actions.push(el("button", {type: "button", "data-testid": "issue-package", title: "所选批次全部成功后才会出证", onclick: issue}, "出证"));
    }
    return el("div", {class: "heading-actions"}, actions);
  }

  function paint() {
    root.dataset.status = pkg.status;
    const blocks = [
      pageHeading(`对账包 #${pkg.id} · ${pkg.title}`,
        `${pkg.code} · 创建人 ${pkg.created_by} · ${time(pkg.created_at)}`, headingAction()),
      el("div", {class: "package-meta"}, packageStatus(pkg),
        el("span", {}, `已选 ${pkg.run_ids?.length || 0} 个执行批次`),
        pkg.note ? el("p", {class: "package-note"}, pkg.note) : null),
      alertBlock(pkg, errorMessage),
    ];

    if (pkg.status === "issued") blocks.push(certificatePanel(pkg));
    if (!["draft", "issued"].includes(pkg.status)) blocks.push(issuingPanel(pkg, user, recover));
    if (pkg.status === "draft") blocks.push(draftEditor(pkg, runs, user, save));

    blocks.push(section("按批次核对差额",
      el("p", {class: "difference-help"}, "差额按「实测件数 − 估算件数」计算；0 表示估算与实测一致。"),
      ...(pkg.batches?.length ? pkg.batches.map(batchSection) : [empty("草稿尚未选择执行批次。")])));

    root.replaceChildren(...blocks.filter(Boolean));
  }

  paint();
  return root;
}

export async function packagesPage(config, user, route) {
  return route.id ? detailPage(config, user, route) : listPage(config, user);
}
