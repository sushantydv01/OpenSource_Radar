export type ApiMode = "static" | "api";

export interface WebRuntimeConfig {
  apiMode: ApiMode;
  apiBaseUrl: string;
  appEnv: string;
}

export function getWebConfig(): WebRuntimeConfig {
  const rawMode = process.env.NEXT_PUBLIC_API_MODE ?? "static";
  if (rawMode !== "static" && rawMode !== "api") {
    throw new Error(`Invalid NEXT_PUBLIC_API_MODE: ${rawMode}`);
  }

  const rawBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
  const rawAppEnv = process.env.NEXT_PUBLIC_APP_ENV ?? "development";

  return {
    apiMode: rawMode,
    apiBaseUrl: rawBaseUrl.replace(/\/+$/, ""),
    appEnv: rawAppEnv,
  };
}
