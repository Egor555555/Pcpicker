#!/usr/bin/env node

const http = require("http");
const https = require("https");
const fs = require("fs");
const path = require("path");
const { URL } = require("url");

// --- Config ---

const CONFIG_PATH = path.join(__dirname, "config.json");
const ERROR_LOG_PATH = path.join(__dirname, "relay-errors.log");
const DEBUG_LOG_PATH = path.join(__dirname, "relay-debug.log");
const CLAUDE_TOOL_INSTRUCTIONS = "";

function loadConfig() {
  if (!fs.existsSync(CONFIG_PATH)) {
    console.error(`Config file not found: ${CONFIG_PATH}`);
    console.error("Create config.json with: { \"apiKey\": \"sk-...\", \"port\": 3000, \"upstream\": \"https://agentrouter.org\" }");
    process.exit(1);
  }
  try {
    return JSON.parse(fs.readFileSync(CONFIG_PATH, "utf-8"));
  } catch (e) {
    console.error(`Failed to parse config.json: ${e.message}`);
    process.exit(1);
  }
}

const config = loadConfig();
const PORT = config.port || 3000;
const UPSTREAM_BASE = config.upstream || "https://agentrouter.org";
const SERVER_API_KEY = config.apiKey || "";

if (!SERVER_API_KEY) {
  console.error("apiKey is not set in config.json");
  process.exit(1);
}

const UPSTREAM_IDENTITY_HEADERS = {
  "User-Agent": "Kilo-Code/4.99.1",
  "HTTP-Referer": "https://kilocode.ai",
  "X-Title": "Kilo Code",
  "X-KiloCode-Version": "4.99.1",
  "X-Stainless-Lang": "js",
  "X-Stainless-Runtime": "node",
  "X-Stainless-Package-Version": "5.12.2",
  "X-Stainless-OS": process.platform === "darwin" ? "MacOS" : process.platform === "win32" ? "Windows" : "Linux",
  "X-Stainless-Arch": process.arch,
};

// --- Models cache ---

let cachedModels = null;
let modelsCacheTime = 0;
const MODELS_CACHE_TTL = 5 * 60 * 1000; // 5 minutes

function fetchModelsFromUpstream() {
  return new Promise((resolve, reject) => {
    const url = new URL("/v1/models", UPSTREAM_BASE);
    const options = {
      hostname: url.hostname,
      port: 443,
      path: url.pathname,
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${SERVER_API_KEY}`,
        ...UPSTREAM_IDENTITY_HEADERS,
      },
    };

    const req = https.request(options, (res) => {
      const chunks = [];
      res.on("data", (chunk) => chunks.push(chunk));
      res.on("end", () => {
        try {
          const body = JSON.parse(Buffer.concat(chunks).toString());
          if (body.data && Array.isArray(body.data)) {
            resolve(body);
          } else {
            reject(new Error(body.error?.message || "Unexpected models response"));
          }
        } catch (e) {
          reject(e);
        }
      });
    });
    req.on("error", reject);
    req.end();
  });
}

async function getModels() {
  const now = Date.now();
  if (cachedModels && now - modelsCacheTime < MODELS_CACHE_TTL) {
    return cachedModels;
  }
  try {
    cachedModels = await fetchModelsFromUpstream();
    modelsCacheTime = now;
    return cachedModels;
  } catch (e) {
    console.error("Failed to fetch models:", e.message);
    if (cachedModels) return cachedModels; // return stale cache
    throw e;
  }
}

// --- Helpers ---

function getApiKey() {
  return SERVER_API_KEY;
}

function jsonResponse(res, status, data) {
  const body = JSON.stringify(data);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
  });
  res.end(body);
}

function appendErrorLog(entry) {
  try {
    fs.appendFileSync(
      ERROR_LOG_PATH,
      `${JSON.stringify({ time: new Date().toISOString(), ...entry })}\n`,
      "utf-8",
    );
  } catch {
    // Ignore logging failures so the relay can keep serving requests.
  }
}

function appendDebugLog(entry) {
  try {
    fs.appendFileSync(
      DEBUG_LOG_PATH,
      `${JSON.stringify({ time: new Date().toISOString(), ...entry })}\n`,
      "utf-8",
    );
  } catch {
    // Ignore debug logging failures.
  }
}

function stringifyContent(content) {
  if (typeof content === "string") {
    return content;
  }
  if (content == null) {
    return "";
  }
  try {
    return JSON.stringify(content);
  } catch {
    return String(content);
  }
}

function shouldDropSseEvent(eventText) {
  const trimmed = eventText.trim();
  if (!trimmed) {
    return false;
  }
  return trimmed === "data: null";
}

function sanitizeSsePayload(rawSse) {
  return rawSse
    .replace(/\r\n/g, "\n")
    .replace(/data:\s*null\n\n/g, "")
    .replace(/\n{3,}/g, "\n\n");
}

function buildSyntheticSseFromCompletion(payload) {
  if (!payload || typeof payload !== "object" || !Array.isArray(payload.choices)) {
    return "data: [DONE]\n\n";
  }

  const id = payload.id || `chatcmpl_${Date.now()}`;
  const created = payload.created || Math.floor(Date.now() / 1000);
  const model = payload.model || "unknown";
  const chunks = [];

  payload.choices.forEach((choice, index) => {
    chunks.push({
      id,
      object: "chat.completion.chunk",
      created,
      model,
      system_fingerprint: null,
      choices: [
        {
          index,
          delta: { role: "assistant", content: "" },
          logprobs: null,
          finish_reason: null,
        },
      ],
      usage: null,
    });

    const content = choice?.message?.content;
    if (typeof content === "string" && content.length > 0) {
      chunks.push({
        id,
        object: "chat.completion.chunk",
        created,
        model,
        system_fingerprint: null,
        choices: [
          {
            index,
            delta: { content },
            logprobs: null,
            finish_reason: null,
          },
        ],
        usage: null,
      });
    }

    const toolCalls = choice?.message?.tool_calls;
    if (Array.isArray(toolCalls)) {
      toolCalls.forEach((toolCall, toolIndex) => {
        chunks.push({
          id,
          object: "chat.completion.chunk",
          created,
          model,
          system_fingerprint: null,
          choices: [
            {
              index,
              delta: {
                tool_calls: [
                  {
                    index: toolIndex,
                    id: toolCall.id,
                    type: toolCall.type,
                    function: {
                      name: toolCall?.function?.name || "",
                      arguments: toolCall?.function?.arguments || "",
                    },
                  },
                ],
              },
              logprobs: null,
              finish_reason: null,
            },
          ],
          usage: null,
        });
      });
    }

    chunks.push({
      id,
      object: "chat.completion.chunk",
      created,
      model,
      system_fingerprint: null,
      choices: [
        {
          index,
          delta: {},
          logprobs: null,
          finish_reason: choice?.finish_reason || "stop",
        },
      ],
      usage: null,
    });
  });

  return `${chunks.map((chunk) => `data: ${JSON.stringify(chunk)}\n\n`).join("")}data: [DONE]\n\n`;
}

function tryParseJson(value) {
  if (typeof value !== "string") {
    return null;
  }
  try {
    return JSON.parse(value);
  } catch {
    return null;
  }
}

function sanitizeResponsePayload(payload, requestBody) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    return payload;
  }
  if (!requestBody?.model?.startsWith("claude-")) {
    return payload;
  }
  if (!Array.isArray(payload.choices) || !Array.isArray(requestBody.tools)) {
    return payload;
  }

  const toolsByName = new Map();
  for (const tool of requestBody.tools) {
    const toolName = tool?.function?.name;
    const properties = tool?.function?.parameters?.properties;
    const required = tool?.function?.parameters?.required;
    if (toolName) {
      toolsByName.set(toolName, {
        required: Array.isArray(required) ? required : [],
        allowedKeys: properties && typeof properties === "object" ? Object.keys(properties) : null,
      });
    }
  }

  let changed = false;
  const sanitizedChoices = payload.choices.map((choice) => {
    const toolCalls = choice?.message?.tool_calls;
    if (!Array.isArray(toolCalls)) {
      return choice;
    }

    appendErrorLog({
      type: "claude_tool_response",
      model: requestBody.model,
      toolCalls,
    });

    let toolCallsChanged = false;
    const validToolCalls = toolCalls.flatMap((toolCall) => {
      const toolName = toolCall?.function?.name;
      const rawArguments = typeof toolCall?.function?.arguments === "string"
        ? toolCall.function.arguments.replace(/\s+/g, "")
        : "";
      const args = tryParseJson(toolCall?.function?.arguments);
      const toolMeta = toolsByName.get(toolName) || { required: [], allowedKeys: null };

      const shouldDropEmptyObject =
        rawArguments === "{}"
        && ((Array.isArray(toolMeta.required) && toolMeta.required.length > 0)
          || (Array.isArray(toolMeta.allowedKeys) && toolMeta.allowedKeys.length > 0));

      const shouldDropDotPath =
        rawArguments === "{\"path\":\".\"}" || rawArguments === "{\"path\":\"./\"}";

      if (shouldDropEmptyObject || shouldDropDotPath) {
        appendErrorLog({
          type: "dropped_tool_call",
          model: requestBody.model,
          reason: shouldDropEmptyObject ? "suspicious_empty_object_arguments" : "suspicious_path_argument",
          toolCall,
        });
        changed = true;
        return [];
      }

      if (!toolName || !args || typeof args !== "object" || Array.isArray(args)) {
        appendErrorLog({
          type: "dropped_tool_call",
          model: requestBody.model,
          reason: "invalid_arguments_json",
          toolCall,
        });
        changed = true;
        return [];
      }

      let sanitizedArgs = args;

      if (Array.isArray(toolMeta.allowedKeys) && toolMeta.allowedKeys.length > 0) {
        const nextArgs = {};
        for (const key of toolMeta.allowedKeys) {
          if (key in args) {
            nextArgs[key] = args[key];
          }
        }

        if (toolMeta.allowedKeys.includes("timeout_ms") && "timeout" in args && !("timeout_ms" in nextArgs)) {
          nextArgs.timeout_ms = args.timeout;
        }

        if (toolMeta.allowedKeys.includes("timeout") && "timeout_ms" in args && !("timeout" in nextArgs)) {
          nextArgs.timeout = args.timeout_ms;
        }

        if (toolName === "grep" && typeof nextArgs.include === "string") {
          const include = nextArgs.include.trim();
          if (include.startsWith(".{")) {
            nextArgs.include = `*${include}`;
          } else if (include.startsWith(".") && !include.startsWith("*.") && !include.includes("*")) {
            nextArgs.include = `*${include}`;
          }
        }

        if (JSON.stringify(nextArgs) !== JSON.stringify(args)) {
          appendErrorLog({
            type: "sanitized_tool_call_args",
            model: requestBody.model,
            toolName,
            before: args,
            after: nextArgs,
          });
          sanitizedArgs = nextArgs;
          changed = true;
          toolCallsChanged = true;
        }
      }

      const required = toolMeta.required;
      for (const field of required) {
        if (!(field in sanitizedArgs) || sanitizedArgs[field] == null || sanitizedArgs[field] === "") {
          appendErrorLog({
            type: "dropped_tool_call",
            model: requestBody.model,
            reason: `missing_required_field:${field}`,
            toolCall,
          });
          changed = true;
          return [];
        }
      }

      if (typeof sanitizedArgs.path === "string") {
        const normalizedPath = sanitizedArgs.path.trim();
        if (!normalizedPath || normalizedPath === "." || normalizedPath === "./") {
          appendErrorLog({
            type: "dropped_tool_call",
            model: requestBody.model,
            reason: "suspicious_path_argument",
            toolCall,
          });
          changed = true;
          return [];
        }
      }

      if (!toolCallsChanged) {
        return [toolCall];
      }

      return [
        {
          ...toolCall,
          function: {
            ...toolCall.function,
            arguments: JSON.stringify(sanitizedArgs),
          },
        },
      ];
    });

    if (validToolCalls.length === toolCalls.length && !toolCallsChanged) {
      return choice;
    }

    const nextMessage = {
      ...choice.message,
      tool_calls: validToolCalls,
    };

    if (validToolCalls.length === 0 && !stringifyContent(nextMessage.content).trim()) {
      nextMessage.content = "I need a concrete tool input before I can continue.";
    }

    return {
      ...choice,
      message: nextMessage,
    };
  });

  return changed ? { ...payload, choices: sanitizedChoices } : payload;
}

function normalizeRequestBody(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return body;
  }

  let changed = false;
  const normalizedBody = { ...body };

  if ("max_completion_tokens" in normalizedBody && !("max_tokens" in normalizedBody)) {
    normalizedBody.max_tokens = normalizedBody.max_completion_tokens;
    delete normalizedBody.max_completion_tokens;
    changed = true;
  }

  const unsupportedKeys = [
    "reasoning_effort",
    "text",
    "verbosity",
    "prediction",
    "service_tier",
    "store",
    "modalities",
    "audio",
    "logit_bias",
    "logprobs",
    "top_logprobs",
    "seed",
    "n",
    "response_format",
    "stream_options",
  ];

  for (const key of unsupportedKeys) {
    if (key in normalizedBody) {
      delete normalizedBody[key];
      changed = true;
    }
  }

  if (Array.isArray(normalizedBody.messages)) {
    let messagesChanged = false;
    const normalizedMessages = [];

    for (const message of normalizedBody.messages) {
      if (!message || typeof message !== "object" || Array.isArray(message)) {
        normalizedMessages.push(message);
        continue;
      }

      if (message.role === "developer") {
        normalizedMessages.push({
          ...message,
          role: "system",
        });
        messagesChanged = true;
        continue;
      }

      if (message.role === "assistant" && Array.isArray(message.tool_calls)) {
        const content = stringifyContent(message.content).trim();
        if (!content) {
          normalizedMessages.push({
            ...message,
            content: " ",
          });
          messagesChanged = true;
        } else {
          normalizedMessages.push(message);
        }
        continue;
      }

      if (message.role === "assistant" && message.content == null) {
        normalizedMessages.push({
          ...message,
          content: " ",
        });
        messagesChanged = true;
        continue;
      }

      normalizedMessages.push(message);
    }

    if (messagesChanged) {
      normalizedBody.messages = normalizedMessages;
      changed = true;
    }
  }

  return changed ? normalizedBody : body;
}

// --- Proxy ---

const RETRYABLE_STATUS_CODES = new Set([429, 500, 502, 503, 504]);
const MAX_RETRIES = 3;
const RETRY_BASE_DELAY_MS = 1000;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function makeUpstreamRequest(options, upstreamBody) {
  return new Promise((resolve, reject) => {
    const proxyReq = https.request(options, (proxyRes) => {
      const chunks = [];
      proxyRes.on("data", (chunk) => chunks.push(chunk));
      proxyRes.on("end", () => {
        const responseBody = Buffer.concat(chunks).toString();
        resolve({ statusCode: proxyRes.statusCode, headers: proxyRes.headers, body: responseBody });
      });
    });
    proxyReq.on("error", reject);
    proxyReq.write(upstreamBody);
    proxyReq.end();
  });
}

function isRetryableError(statusCode, responseBody) {
  if (RETRYABLE_STATUS_CODES.has(statusCode)) return true;
  if (statusCode === 400) {
    const parsed = tryParseJson(responseBody);
    const msg = parsed?.error?.message || "";
    if (msg.includes("overloaded") || msg.includes("capacity") || msg.includes("rate") || msg.includes("too many")) return true;
  }
  return false;
}

function cleanUpstreamError(responseBody, statusCode) {
  const parsed = tryParseJson(responseBody);
  const rawMsg = parsed?.error?.message || `Upstream error (${statusCode})`;
  const disabledPatterns = ["organization has been disabled", "account has been disabled", "account is disabled", "organization is disabled"];
  const lowerMsg = rawMsg.toLowerCase();
  for (const pat of disabledPatterns) {
    if (lowerMsg.includes(pat)) {
      return "API key is invalid or disabled. Please update your apiKey in config.json.";
    }
  }
  if (lowerMsg.includes("rate limit") || lowerMsg.includes("too many requests")) {
    return "Rate limit reached. Retrying...";
  }
  if (lowerMsg.includes("overloaded") || lowerMsg.includes("capacity")) {
    return "Model is temporarily overloaded. Retrying...";
  }
  return rawMsg;
}

function proxyRequest(req, res, upstreamPath) {
  const apiKey = getApiKey();

  let body = [];
  req.on("data", (chunk) => body.push(chunk));
  req.on("end", async () => {
    const rawBody = Buffer.concat(body);
    let parsedBody;
    try {
      parsedBody = JSON.parse(rawBody.toString());
    } catch {
      jsonResponse(res, 400, {
        error: {
          message: "Invalid JSON in request body",
          type: "invalid_request_error",
          code: "parse_error",
        },
      });
      return;
    }

    const normalizedBody = normalizeRequestBody(parsedBody);
    const isStream = normalizedBody.stream === true;
    const upstreamBody = Buffer.from(JSON.stringify(normalizedBody));

    if (normalizedBody.model) {
      appendDebugLog({
        type: "request",
        model: normalizedBody.model,
        upstreamPath,
        body: normalizedBody,
      });
    }

    const url = new URL(upstreamPath, UPSTREAM_BASE);
    const headers = {
      "Content-Type": "application/json",
      Accept: isStream ? "text/event-stream" : "application/json",
      Authorization: `Bearer ${apiKey}`,
      ...UPSTREAM_IDENTITY_HEADERS,
    };

    const options = {
      hostname: url.hostname,
      port: 443,
      path: url.pathname,
      method: "POST",
      headers,
    };

    let lastUpstreamRes = null;
    for (let attempt = 0; attempt < MAX_RETRIES; attempt++) {
      try {
        lastUpstreamRes = await makeUpstreamRequest(options, upstreamBody);
      } catch (err) {
        console.error(`Upstream request failed (attempt ${attempt + 1}/${MAX_RETRIES}):`, err.message);
        if (attempt < MAX_RETRIES - 1) {
          await sleep(RETRY_BASE_DELAY_MS * (attempt + 1));
          continue;
        }
        jsonResponse(res, 502, {
          error: {
            message: "Upstream error: all retry attempts failed",
            type: "upstream_error",
            code: "proxy_error",
          },
        });
        return;
      }

      if (isRetryableError(lastUpstreamRes.statusCode, lastUpstreamRes.body) && attempt < MAX_RETRIES - 1) {
        const delay = RETRY_BASE_DELAY_MS * Math.pow(2, attempt);
        console.error(`Upstream ${lastUpstreamRes.statusCode} (attempt ${attempt + 1}/${MAX_RETRIES}), retrying in ${delay}ms...`);
        appendErrorLog({
          type: "retry",
          model: normalizedBody.model || null,
          statusCode: lastUpstreamRes.statusCode,
          attempt: attempt + 1,
        });
        await sleep(delay);
        continue;
      }

      break;
    }

    if (!lastUpstreamRes) {
      jsonResponse(res, 502, {
        error: {
          message: "Upstream error: no response received",
          type: "upstream_error",
          code: "proxy_error",
        },
      });
      return;
    }

    const proxyRes = lastUpstreamRes;

    if (isStream && proxyRes.statusCode < 400) {
      const rawSse = proxyRes.body;
      const cleanedSse = sanitizeSsePayload(rawSse);
      if (cleanedSse !== rawSse) {
        appendErrorLog({
          type: "dropped_sse_event",
          model: normalizedBody.model || null,
          eventText: "data: null",
        });
      }
      res.writeHead(proxyRes.statusCode, {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
        "Access-Control-Allow-Origin": "*",
      });
      res.end(cleanedSse);
      return;
    }

    let finalResponseBody = proxyRes.body;

    if (proxyRes.statusCode < 400) {
      const parsedResponse = tryParseJson(proxyRes.body);
      const sanitizedResponse = sanitizeResponsePayload(parsedResponse, normalizedBody);
      if (sanitizedResponse !== parsedResponse) {
        finalResponseBody = JSON.stringify(sanitizedResponse);
      }
    }

    if (proxyRes.statusCode >= 400) {
      console.error(`Upstream ${proxyRes.statusCode} for ${normalizedBody.model || "unknown model"}: ${proxyRes.body}`);
      appendErrorLog({
        model: normalizedBody.model || null,
        statusCode: proxyRes.statusCode,
        requestBody: normalizedBody,
        responseBody: proxyRes.body,
      });

      const cleanMsg = cleanUpstreamError(proxyRes.body, proxyRes.statusCode);
      const errPayload = {
        error: {
          message: cleanMsg,
          type: "upstream_error",
          code: "proxy_error",
        },
      };
      res.writeHead(proxyRes.statusCode, {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": "*",
      });
      res.end(JSON.stringify(errPayload));
      return;
    }

    if (typeof normalizedBody.model === "string" && normalizedBody.model.startsWith("claude-")) {
      appendDebugLog({
        type: "response",
        model: normalizedBody.model,
        upstreamPath,
        statusCode: proxyRes.statusCode,
        body: tryParseJson(finalResponseBody) || finalResponseBody,
      });
    }

    res.writeHead(proxyRes.statusCode, {
      "Content-Type": proxyRes.headers["content-type"] || "application/json",
      "Access-Control-Allow-Origin": "*",
    });
    res.end(finalResponseBody);
  });
}

// --- Server ---

const server = http.createServer(async (req, res) => {
  // CORS preflight
  if (req.method === "OPTIONS") {
    res.writeHead(204, {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers":
        "Content-Type, Authorization, HTTP-Referer, X-Title, X-Request-Id",
      "Access-Control-Max-Age": "86400",
    });
    res.end();
    return;
  }

  const reqUrl = new URL(req.url, `http://localhost:${PORT}`);
  const pathname = reqUrl.pathname;

  // GET /v1/models
  if (pathname === "/v1/models" && req.method === "GET") {
    try {
      const models = await getModels();
      jsonResponse(res, 200, models);
    } catch (e) {
      jsonResponse(res, 502, {
        error: { message: `Failed to fetch models: ${e.message}`, type: "upstream_error" },
      });
    }
    return;
  }

  // GET /v1/models/:id
  if (pathname.startsWith("/v1/models/") && req.method === "GET") {
    try {
      const models = await getModels();
      const modelId = decodeURIComponent(pathname.slice("/v1/models/".length));
      const model = models.data.find((m) => m.id === modelId);
      if (model) {
        jsonResponse(res, 200, model);
      } else {
        jsonResponse(res, 404, {
          error: { message: `Model '${modelId}' not found`, type: "not_found" },
        });
      }
    } catch (e) {
      jsonResponse(res, 502, {
        error: { message: `Failed to fetch models: ${e.message}`, type: "upstream_error" },
      });
    }
    return;
  }

  // POST /v1/chat/completions
  if (pathname === "/v1/chat/completions" && req.method === "POST") {
    return proxyRequest(req, res, "/v1/chat/completions");
  }

  // POST /v1/completions (legacy)
  if (pathname === "/v1/completions" && req.method === "POST") {
    return proxyRequest(req, res, "/v1/completions");
  }

  // POST /v1/embeddings
  if (pathname === "/v1/embeddings" && req.method === "POST") {
    return proxyRequest(req, res, "/v1/embeddings");
  }

  // Health check
  if (pathname === "/health" || pathname === "/") {
    jsonResponse(res, 200, { status: "ok", upstream: UPSTREAM_BASE });
    return;
  }

  jsonResponse(res, 404, {
    error: {
      message: `Unknown endpoint: ${req.method} ${pathname}`,
      type: "not_found",
      code: "endpoint_not_found",
    },
  });
});

server.listen(PORT, () => {
  console.log(`AgentRouter relay server listening on http://localhost:${PORT}`);
  console.log(`Upstream: ${UPSTREAM_BASE}`);
  console.log(`API key: configured via config.json`);
  console.log();
  console.log("Endpoints:");
  console.log("  GET  /v1/models          — models list (fetched from upstream)");
  console.log("  POST /v1/chat/completions");
  console.log("  POST /v1/completions");
  console.log("  POST /v1/embeddings");
  console.log("  GET  /health");
});
