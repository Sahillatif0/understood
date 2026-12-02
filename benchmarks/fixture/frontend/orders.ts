import { httpRequest as request } from "./client.js";
import unavailable from "./unavailable.js";

export function loadOrders() {
  return request("/orders");
}

export function loadFallback() {
  return unavailable();
}
