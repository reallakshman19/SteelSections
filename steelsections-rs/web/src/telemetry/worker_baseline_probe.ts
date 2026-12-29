export interface BrowserRunReceipt {
  engine: 'pyodide' | 'rust-wasm';
  workloadId: string;
  isColdStart: boolean;
  revision: number;
  coldWorkerBootMs: number;
  runtimePkgLoadMs: number;
  mainToWorkerEncodeMs: number;
  workerCompileMs: number;
  workerSolveAndRecoverMs: number;
  workerDesignChecksMs: number;
  workerToMainSummaryMs: number;
  timeToUiVisibleMs: number;
  summaryPayloadBytes: number;
  fullExportEncodeMs: number;
  fullExportHashMs: number;
  fullExportBytes: number;
  jsHeapUsedMb: number | null;
  solverCounters: Record<string, number | boolean | string>;
  pythonOrRustStagesMs: Record<string, { total_ms: number; calls: number; max_ms: number }>;
}

export class MainThreadBaselineProbe {
  private coldBootMs = 0;
  private pkgLoadMs = 0;
  private hasRun = false;

  recordBoot(coldBootMs: number, pkgLoadMs: number): void {
    this.coldBootMs = coldBootMs;
    this.pkgLoadMs = pkgLoadMs;
  }

  startInteractiveSolve(engine: 'pyodide' | 'rust-wasm', workloadId: string, revision: number) {
    const tClick = performance.now();
    const isColdStart = !this.hasRun;
    this.hasRun = true;
    return {
      markEncoded: () => performance.now() - tClick,
      finishSummary: (
        mainToWorkerEncodeMs: number,
        w: {
          compileMs: number; solveAndRecoverMs: number; designChecksMs: number;
          workerPostSentAt: number; summaryBytes: number;
          counters: Record<string, number | boolean | string>;
          stagesMs: Record<string, { total_ms: number; calls: number; max_ms: number }>;
        },
      ): BrowserRunReceipt => {
        const tVisible = performance.now();
        const mem = (performance as Performance & { memory?: { usedJSHeapSize: number } }).memory;
        return {
          engine, workloadId, isColdStart, revision,
          coldWorkerBootMs: isColdStart ? this.coldBootMs : 0,
          runtimePkgLoadMs: isColdStart ? this.pkgLoadMs : 0,
          mainToWorkerEncodeMs,
          workerCompileMs: w.compileMs, workerSolveAndRecoverMs: w.solveAndRecoverMs,
          workerDesignChecksMs: w.designChecksMs,
          workerToMainSummaryMs: Math.max(0, tVisible - w.workerPostSentAt),
          timeToUiVisibleMs: tVisible - tClick, summaryPayloadBytes: w.summaryBytes,
          fullExportEncodeMs: 0, fullExportHashMs: 0, fullExportBytes: 0,
          jsHeapUsedMb: mem ? +(mem.usedJSHeapSize / (1024 * 1024)).toFixed(2) : null,
          solverCounters: w.counters, pythonOrRustStagesMs: w.stagesMs,
        };
      },
    };
  }
}

export async function measureFullExport(
  produceExportBytes: () => Promise<{ bytes: Uint8Array; encodeMs: number }>,
): Promise<{ fullExportEncodeMs: number; fullExportHashMs: number; fullExportBytes: number; sha256Hex: string }> {
  const { bytes, encodeMs } = await produceExportBytes();
  const tHash = performance.now();
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  const fullExportHashMs = performance.now() - tHash;
  const sha256Hex = Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, '0')).join('');
  return { fullExportEncodeMs: encodeMs, fullExportHashMs, fullExportBytes: bytes.byteLength, sha256Hex };
}
