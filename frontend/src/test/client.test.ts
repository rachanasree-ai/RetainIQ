import { afterEach, expect, test, vi } from "vitest";

import { api, ApiError, describeError, setSessionEndHandler, signIn } from "../api/client";
import { failure, fakeApi, status } from "./helpers";

afterEach(() => setSessionEndHandler(() => {}));

test("an expired token is renewed once, even when many requests notice it together", async () => {
  let valid = false;
  const calls = fakeApi({
    "POST /auth/refresh": () => {
      valid = true;
      return { access_token: "new" };
    },
    "GET /models": () => (valid ? ["model"] : failure(401, "Expired")),
    "GET /customers": () => (valid ? ["customer"] : failure(401, "Expired")),
  });
  const results = await Promise.all([api.get("/models"), api.get("/customers")]);
  expect(results).toEqual([["model"], ["customer"]]);
  expect(calls.filter((call) => call.path === "/auth/refresh")).toHaveLength(1);
});

test("when the login has ended, the app is told and the error is passed on", async () => {
  const ended = vi.fn();
  setSessionEndHandler(ended);
  fakeApi({
    "POST /auth/refresh": failure(401, "Sign in again"),
    "GET /models": () => failure(401, "Expired"),
  });
  await expect(api.get("/models")).rejects.toMatchObject({ status: 401 });
  expect(ended).toHaveBeenCalledOnce();
});

test("a wrong password does not start a renewal", async () => {
  const calls = fakeApi({ "POST /auth/login": failure(401, "Wrong email or password") });
  await expect(signIn("a@b.co", "x")).rejects.toThrow("Wrong email or password");
  expect(calls).toHaveLength(1);
});

test("empty filters are not sent", async () => {
  const calls = fakeApi({ "GET /customers": [] });
  await api.get("/customers", { risk: "High", plan: "", search: undefined, page: 1 });
  expect(calls[0]?.query.toString()).toBe("risk=High&page=1");
});

test("problems are explained in plain words", async () => {
  const details = [{ field: "body.full_name", message: "Value error, Too short" }];
  expect(describeError(new ApiError(422, "Invalid", details))).toBe("full name: Too short");
  expect(describeError(new TypeError("x is undefined"))).not.toContain("undefined");

  fakeApi({ "GET /models": () => status(502) });
  const error = await api.get("/models").catch((reason: unknown) => reason);
  expect(describeError(error)).toContain("not answering");

  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
  const offline = await api.get("/models").catch((reason: unknown) => reason);
  expect(describeError(offline)).toContain("Cannot reach");
});
