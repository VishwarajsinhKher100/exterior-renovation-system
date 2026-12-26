import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import MaterialCatalogue from "../MaterialCatalogue";
import * as api from "../../services/api";

vi.mock("../../services/api", () => ({
  fetchMaterials: vi.fn(),
  parseApiError: vi.fn((err) => ({ message: err?.message || "Error" })),
}));

const SAMPLE = [
  {
    material_id: "mat-paint-exterior-01",
    name: "Exterior Paint",
    category: "Paint",
    description: "Weather-resistant acrylic emulsion",
    unit: "Litre",
    coverage_per_unit: 100,
    material_rate: 350,
    labour_rate: 18,
    wastage_percentage: 8,
    preview_image: "",
  },
  {
    material_id: "mat-glass-railing-01",
    name: "Glass Railing",
    category: "Glass Railing",
    description: "Toughened balcony balustrade glass",
    unit: "Running ft.",
    coverage_per_unit: 1,
    material_rate: 1200,
    labour_rate: 250,
    wastage_percentage: 5,
    preview_image: "",
  },
];

describe("MaterialCatalogue", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.fetchMaterials.mockResolvedValue(SAMPLE);
  });

  it("renders seeded materials, filters by category, and selects a snapshot", async () => {
    const onSelect = vi.fn();
    render(<MaterialCatalogue onSelectMaterial={onSelect} />);

    expect(await screen.findByText("Exterior Paint")).toBeInTheDocument();
    expect(screen.getByText("Glass Railing")).toBeInTheDocument();

    api.fetchMaterials.mockResolvedValueOnce([SAMPLE[0]]);
    fireEvent.click(screen.getByRole("tab", { name: "Paint" }));

    await waitFor(() => {
      expect(api.fetchMaterials).toHaveBeenLastCalledWith(
        expect.objectContaining({ category: "Paint" })
      );
    });

    const selectButtons = screen.getAllByRole("button", { name: "Select" });
    fireEvent.click(selectButtons[0]);

    expect(onSelect).toHaveBeenCalledWith(
      expect.objectContaining({
        material_id: "mat-paint-exterior-01",
        material_rate: 350,
        snapshotted_at: expect.any(String),
      })
    );
  });

  it("loads material previews from the frontend assets", async () => {
    api.fetchMaterials.mockResolvedValueOnce([
      {
        ...SAMPLE[0],
        preview_image: "/assets/sample_data/materials/exterior-paint.jpg",
      },
    ]);

    render(<MaterialCatalogue />);

    const image = await screen.findByRole("img", {
      name: "Exterior Paint texture preview",
    });
    expect(image.getAttribute("src")).toContain("exterior-paint.jpg");
    expect(image.getAttribute("src")).not.toContain("127.0.0.1:8000");
  });
});
