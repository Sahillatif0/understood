import React, { type ReactNode, useState as state } from "react";
import type { Result } from "./types";
import * as storage from "./storage";
import "./style.css";
export { get as load } from "./storage";

export class Service {
  run(input: ReactNode): Result {
    return storage.save(input);
  }
}

export const Button = (value: string) => <button>{state(value)}</button>;
export default Button;
