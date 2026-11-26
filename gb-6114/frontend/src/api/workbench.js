import { request } from "./http.js";

export const api = {
  config: () => request("/workbench"),
  login: data => request("/auth/login", {method: "POST", data}),
  cases: () => request("/cases"),
  createCase: data => request("/cases", {method: "POST", data}),
  runs: () => request("/runs"),
  run: (id, signal) => request(`/runs/${id}`, {signal}),
  enqueue: (id, data) => request(`/cases/${id}/runs`, {method: "POST", data}),
  review: id => request(`/runs/${id}/review`),
  submitReview: (id, data) => request(`/runs/${id}/review`, {method: "POST", data}),
  export: id => request(`/runs/${id}/export`, {raw: true}),
  packages: () => request("/packages"),
  package: id => request(`/packages/${id}`),
  createPackage: data => request("/packages", {method: "POST", data}),
  updatePackage: (id, data) => request(`/packages/${id}`, {method: "PATCH", data}),
  issuePackage: id => request(`/packages/${id}/issue`, {method: "POST", data: {}}),
  certifyPackage: id => request(`/packages/${id}/certify`, {method: "POST", data: {}}),
  recoverPackages: () => request("/packages/recover", {method: "POST", data: {}}),
  recoverPackage: id => request(`/packages/${id}/recover`, {method: "POST", data: {}}),
  packageExport: id => request(`/packages/${id}/export`, {raw: true}),
  audit: () => request("/audit", {signal: AbortSignal.timeout(5000)}),
};
