const routes = ["overview", "cases", "runs", "evidence", "packages"];
const routeAliases = {
  handovers: "packages",
  handover: "packages",
  handoff: "packages",
  "handover-packages": "packages",
  "handoff-packages": "packages",
  "shift-handovers": "packages",
  package: "packages",
  reconciliations: "packages",
  "reconciliation-batches": "packages",
  "reconciliation-packages": "packages",
  reconciliation: "packages",
};

export function activeRoute() {
  const raw = location.hash.slice(1) || "overview";
  const segments = raw.split("/").filter(Boolean);
  let name = routeAliases[segments[0]] || segments[0];
  let idSegment = segments[1];

  // Supports #reconciliation/packages/1 as well as #packages/1.
  if (segments[0] === "reconciliation" && segments[1] === "packages") {
    name = "packages";
    idSegment = segments[2];
  }

  const id = /^\d+$/.test(idSegment || "") ? Number(idSegment) : null;
  return {name: routes.includes(name) ? name : "overview", id, param: idSegment || null, raw};
}

export function navigate(route) {
  location.hash = route;
}

export { routes };
