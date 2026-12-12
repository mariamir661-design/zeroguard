import { createReadStream, createWriteStream } from "node:fs";
import { createInterface } from "node:readline";
import { Readable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { createGzip } from "node:zlib";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const backendRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const inputPath = resolve(process.argv[2] || `${backendRoot}/data/datasets/megavul_full_normalized.jsonl`);
const outputPath = resolve(process.argv[3] || `${backendRoot}/data/datasets/megavul_full_normalized.sanitized.jsonl.gz`);
const email = /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi;
const privateKey = /-----BEGIN (?:RSA |OPENSSH |EC |DSA |PGP )?PRIVATE KEY-----/i;
const credential = /(?:api[_-]?key|access[_-]?token|secret[_-]?key|password)\s*[:=]\s*["']?[^"'\s,;]{8,}["']?/i;
const token = /(?:AIza[0-9A-Za-z_-]{35}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9_]{30,}|sk_live_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{20,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})/;

let records = 0;
let redactedEmails = 0;
let droppedSensitiveRows = 0;

function sanitize(value) {
  if (typeof value === "string") {
    const cleaned = value.replace(email, () => {
      redactedEmails += 1;
      return "[REDACTED_EMAIL]";
    });
    return cleaned;
  }
  if (Array.isArray(value)) return value.map(sanitize);
  if (value && typeof value === "object") {
    for (const [key, child] of Object.entries(value)) value[key] = sanitize(child);
  }
  return value;
}

async function* rows() {
  const input = createInterface({ input: createReadStream(inputPath, { encoding: "utf8" }), crlfDelay: Infinity });
  for await (const line of input) {
    if (!line.trim()) continue;
    const record = JSON.parse(line);
    const searchable = JSON.stringify(record);
    if (privateKey.test(searchable) || credential.test(searchable) || token.test(searchable)) {
      droppedSensitiveRows += 1;
      continue;
    }
    records += 1;
    yield `${JSON.stringify(sanitize({
      code: record.code,
      language: record.language,
      label: record.label,
    }))}\n`;
  }
}

await pipeline(Readable.from(rows()), createGzip({ level: 9 }), createWriteStream(outputPath));
console.log(JSON.stringify({ inputPath, outputPath, records, redactedEmails, droppedSensitiveRows }));
