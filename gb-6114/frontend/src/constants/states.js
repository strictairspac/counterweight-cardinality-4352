export const States = Object.freeze({
  queued: "等待执行", done: "已完成", failed: "执行失败",
});

export const PackageStates = Object.freeze({
  draft: "草稿", issuing: "出证中断待恢复", issued: "已出证",
  interrupted: "出证中断待恢复", certifying: "出证处理中", recovery_pending: "出证中断待恢复",
});

export const Actions = Object.freeze({
  create_case: "登记资料", enqueue: "提交执行", done: "执行完成", failed: "执行失败", review: "复核签署",
  create_package: "建立对账包", update_package: "调整对账包", issue_package: "对账出证", recover_package: "恢复对账包",
});
