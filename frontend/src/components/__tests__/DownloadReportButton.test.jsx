// @vitest-environment jsdom
import React from "react";
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react";
import { vi, describe, it, expect, beforeEach, afterEach } from "vitest";
import axios from "axios";
import DownloadReportButton from "../DownloadReportButton";

vi.mock("axios");

describe("DownloadReportButton", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.URL.createObjectURL = vi.fn(() => "blob:http://localhost/report-1");
    window.URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    cleanup();
  });

  it("downloads the PDF and keeps its object URL alive until the browser can consume it", async () => {
    axios.get.mockResolvedValueOnce({ data: new Blob(["%PDF-1.4"], { type: "application/pdf" }) });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(<DownloadReportButton projectId={7} projectName="Green House" designVersion="v2" />);
    fireEvent.click(screen.getByRole("button", { name: /download report/i }));

    await waitFor(() => {
      expect(axios.get).toHaveBeenCalledWith("http://127.0.0.1:8000/api/projects/7/report", {
        params: { design_version: "v2" },
        responseType: "blob",
      });
      expect(window.URL.createObjectURL).toHaveBeenCalledOnce();
    });
    expect(window.URL.revokeObjectURL).not.toHaveBeenCalled();
    clickSpy.mockRestore();
  });

  it("shows inline error feedback on failure", async () => {
    axios.get.mockRejectedValueOnce({ response: { status: 404 } });

    render(<DownloadReportButton projectId={99} projectName="Missing" />);
    fireEvent.click(screen.getByRole("button", { name: /download report/i }));

    expect((await screen.findByRole("alert")).textContent).toMatch(/project not found/i);
  });

  it("does not download an HTML fallback as a PDF", async () => {
    axios.get.mockResolvedValueOnce({ data: new Blob(["<!doctype html>"], { type: "text/html" }) });

    render(<DownloadReportButton projectId="abc" projectName="My House" />);
    fireEvent.click(screen.getByRole("button", { name: /download report/i }));

    expect((await screen.findByRole("alert")).textContent).toMatch(/did not return a valid pdf/i);
    expect(window.URL.createObjectURL).not.toHaveBeenCalled();
  });
});
