# Exterior Renovation System

## Project Introduction

The Exterior Renovation System is a full-stack planning application for visualizing exterior building improvements and estimating their quantity and cost. A user uploads a house photograph, marks building regions, assigns renovation materials, records approximate dimensions, reviews a before-and-after preview, and downloads an advisory PDF report.

The application is intended as a pre-construction decision-support tool. It combines image region editing, basic image quality checks, optional segmentation assistance, material assignments, surface measurements, quantity calculations, and cost estimation in one workflow.

## Features

- Create and manage renovation projects.
- Upload JPG, JPEG, or PNG exterior photographs, including drag-and-drop upload.
- Validate image format, size, dimensions, readability, lighting, blur, and basic structure.
- Draw, edit, confirm, and delete polygons around building surfaces and openings.
- Use optional prompt-guided region segmentation with positive/negative clicks or a bounding box.
- Classify regions as walls, pillars, balconies, railings, doors, windows, glazing, and other exterior types.
- Generate and store binary PNG masks for each building region.
- Browse, search, add, update, and assign a seeded material catalogue.
- Create design versions, duplicate versions, and activate one version as the current design.
- Generate a mask-overlay renovation preview or an AI inpainting preview.
- Apply measurement scale assumptions and manual, reference-based, or assumption-based dimensions.
- Calculate wall, balcony, pillar, cladding, opening, and railing measurements.
- Calculate material quantities for paint, tiles, stone cladding, panels, texture finishes, and railings.
- Configure coverage, coats, wastage, tile dimensions, allowances, material rates, and labour rates.
- Calculate material cost, labour cost, category totals, and the grand total.
- Save estimates and region measurements per project and design version.
- Download a five-page A4 PDF report containing project details, original and redesigned images, assignments, areas, quantities, costs, assumptions, and limitations.
- Store project data and generated files on the local backend.

## Technology Stack

### Frontend

- React 19
- Vite 8
- Tailwind CSS 4
- React Router
- Axios
- Konva and react-konva for interactive region polygons
- Lucide React
- Vitest and Testing Library
- Oxlint

### Backend

- Python
- FastAPI
- Uvicorn
- Pydantic and Pydantic Settings
- SQLAlchemy
- Pillow
- NumPy
- OpenCV
- ReportLab
- HTTPX for optional inpainting provider requests

### Database

- SQLite through SQLAlchemy
- Default database file: `backend/renovation.db`
- SQLAlchemy creates tables automatically at application startup.

### Image, AI, and Report Tools

- OpenCV GrabCut and contour extraction for segmentation assistance
- Optional local SAM/SAM 2 adapter hook
- Optional HTTP inpainting adapter
- Pillow and OpenCV for image validation and mask overlays
- ReportLab for A4 PDF report generation

## Architecture

The system uses a React single-page application and a FastAPI REST backend.

1. The React frontend communicates with the backend through JSON and multipart HTTP requests.
2. Uploaded images are stored under `backend/uploads/<project-id>/`.
3. FastAPI validates the image, stores project metadata, and creates an SQLite database record.
4. Building regions are stored in SQLite. Each region also has a normalized polygon and a generated binary PNG mask under the project's upload directory.
5. The region editor sends manual polygons or segmentation prompts to the backend. OpenCV can assist with segmentation; SAM/SAM 2 weights can be enabled through server configuration, but manual editing remains available.
6. Material assignments and design versions are stored in SQLAlchemy models. Each version retains its own assignments and saved rate snapshot.
7. The measurement service converts region pixels or user dimensions into estimated feet and square feet.
8. The quantity and cost services receive area/length inputs and return transparent quantity and cost breakdowns.
9. The redesign service combines region masks with assigned material textures in an OpenCV overlay. If an external inpainting endpoint is configured, it can instead send the image, prompt, and mask to that provider.
10. Generated previews are stored under `backend/generated/`, while PDF reports are stored under `backend/reports/<project-id>/`.
11. `/uploads` and `/generated` are mounted as static paths by FastAPI so the frontend can display original images and previews.

## Application Workflow

1. **Create or open a project**
   - Create a named project or reopen an existing project from the dashboard.

2. **Upload and validate an exterior image**
   - Upload a clear JPG, JPEG, or PNG house exterior. The backend checks file size, dimensions, decoding, luminance, blur, edge density, and other basic quality thresholds.

3. **Mark building regions**
   - Draw polygons manually, or use AI segmentation assistance with positive/negative points or a bounding box.
   - Select a region type, save the polygon, and confirm the regions. Windows and doors are marked as openings/exclusions.

4. **Assign materials**
   - Select a material from the catalogue for each region.
   - Openings are prevented from receiving finish assignments unless an explicit override is used.
   - Create design versions to compare different material combinations.

5. **Generate a before-and-after preview**
   - The backend creates a texture mask-overlay preview.
   - When `AI_INPAINTING_ENDPOINT_URL` and `AI_INPAINTING_API_KEY` are configured, the system can request an AI inpainting preview instead.
   - If AI is unavailable and fallback is allowed, the system returns the local overlay preview with a warning.

6. **Enter dimensions and reference measurements**
   - Define a reference object, its real-world length, and its pixel span to derive a feet-per-pixel scale.
   - Enter width, height, depth, exposed sides, railing length, and opening deductions for each region.

7. **Calculate quantities and cost**
   - The backend applies coverage, coat count, wastage, tile dimensions, and railing allowances.
   - Material and labour costs are calculated and saved against the selected design version.

8. **Download the report**
   - The report endpoint combines original and redesigned images, assignments, area summaries, quantities, costs, and limitations into a PDF.

## Installation Instructions

### Prerequisites

- Python 3.10 or newer
- Node.js and npm
- A terminal with access to the project directory

### 1. Clone and enter the repository

```bash
git clone <repository-url>
cd exterior-renovation-system
```

### 2. Install and run the backend

```bash
cd backend
python -m venv .venv
```

Activate the environment:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# Windows Command Prompt
.venv\Scripts\activate.bat

# macOS/Linux
source .venv/bin/activate
```

Install the Python dependencies:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Start the API:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Run it from the `backend/` directory so imports such as `app.main` resolve correctly. The API documentation is available at:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### 3. Install and run the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` or the URL printed by Vite.

The frontend uses `VITE_API_URL` when set and otherwise defaults to `http://127.0.0.1:8000`.

Optional frontend configuration:

```bash
# frontend/.env
VITE_API_URL=http://127.0.0.1:8000
```

Backend environment variables can be placed in `backend/.env`. Optional AI settings include:

```bash
AI_ASSIST_ENABLED=true
AI_ADAPTER_BACKEND=heuristic_fallback
AI_ASSIST_TIMEOUT_SEC=15
AI_MAX_CANDIDATES=3

# Only needed for local SAM/SAM 2 support
AI_CHECKPOINT_PATH=/absolute/path/to/checkpoint.pth
AI_DEVICE=cpu

# External HTTP inpainting provider
AI_INPAINTING_ENDPOINT_URL=https://provider.example/inpaint
AI_INPAINTING_API_KEY=<provider-api-key>
```

Do not expose API keys to the frontend or commit them to source control.

### 4. Build and test

Frontend build:

```bash
cd frontend
npm run build
npm run lint
npx vitest run
```

Backend tests:

```bash
cd backend
pytest
```

## API Documentation

The backend exposes the following important endpoint groups:

### Projects

- `POST /api/projects/upload` - Upload or replace a project image and return image and quality metadata.
- `GET /api/projects` - List projects.
- `GET /api/projects/{project_id}` - Get project details, regions, and measurement summary.
- `DELETE /api/projects/{project_id}` - Delete a project and its stored files.
- `GET /api/projects/{project_id}/original-image` - Return the original uploaded image.

### Regions

- `GET /api/projects/{project_id}/regions` - List regions.
- `POST /api/projects/{project_id}/regions` - Create a region polygon and binary mask.
- `PUT /api/projects/{project_id}/regions/{region_id}` - Update region metadata or polygon.
- `DELETE /api/projects/{project_id}/regions/{region_id}` - Delete a region and mask.
- `GET /api/projects/{project_id}/regions/{region_id}/mask` - Download a region mask.
- `POST /api/projects/{project_id}/regions/segment-assist` - Request a segmentation candidate.

### Materials and Assignments

- `GET /api/materials` - List or search materials.
- `POST /api/materials` - Add a material.
- `PUT /api/materials/{material_id}` - Update material rates or properties.
- `GET /api/projects/{project_id}/assignments` - Return design versions and assignments.
- `POST /api/projects/{project_id}/assignments` - Assign or replace a material for a region and version.
- `DELETE /api/projects/{project_id}/assignments/{region_id}` - Remove an assignment.
- `POST /api/projects/{project_id}/versions` - Create a design version.
- `POST /api/projects/{project_id}/versions/{version_id}/activate` - Activate a version.

### Measurements, Quantities, and Costs

- `POST /api/projects/{project_id}/measurements` - Save region dimensions and calculate a measurement summary.
- `GET /api/projects/{project_id}/measurements` - Retrieve saved measurements.
- `POST /api/quantities/calculate` - Calculate one material quantity.
- `POST /api/quantities/calculate-batch` - Calculate multiple material quantities.
- `POST /api/estimation/calculate` - Calculate or save a complete cost estimate.
- `GET /api/estimation/{project_id}?design_version=1` - Retrieve a saved estimate.

### Previews and Reports

- `POST /api/projects/{project_id}/redesign` - Generate an overlay or external-AI redesign preview.
- `GET /api/projects/{project_id}/redesign?design_version=1` - Retrieve the latest redesign preview for a version.
- `GET /api/projects/{project_id}/report?design_version=1` - Generate and download a PDF report.

Full request and response schemas are available at `/docs`.

## Area Estimation Methodology

### Region Selection

Regions are selected in the interactive Konva editor. A user draws a polygon around a facade surface or linear feature and chooses a region type. Optional prompt-guided segmentation can suggest a candidate polygon, but the user must select and confirm it. Positive and negative clicks or a bounding box are normalized to image coordinates.

OpenCV creates a binary mask for every confirmed polygon. Masked windows, doors, glazing, and openings are excluded from finish painting or overlay application.

### Dimensions

The system obtains dimensions in four ways:

- **User-measured:** The user enters width, height, depth, or linear length directly in feet.
- **Reference-based:** The user identifies a reference object's measured span and corresponding pixel span. The backend calculates `feet_per_pixel = real_world_feet / pixel_span` and scales pixel polygon bounds.
- **Assumption-based:** The system can apply a default or assumed feet-per-pixel scale.
- **Manual correction:** The user replaces a calculated value or enters the final result directly.

For each region, width and height are taken from saved values or derived from normalized polygon bounds converted to pixels and feet.

### Reference Measurements

A reference measurement uses this relationship:

```text
scale (ft/pixel) = known real-world distance (ft) / measured pixel distance (px)
width (ft) = pixel_width * scale
height (ft) = pixel_height * scale
```

The reference should be on the same plane as the surface being measured. The frontend and backend attach warnings for assumptions and perspective risk.

### Wall and Surface Areas

For a standard surface region:

```text
gross wall area = width * height
net wall area = max(0, gross wall area - explicit openings - linked opening areas)
```

Opening regions can be linked to a surface, or an opening area can be entered directly. Linked opening areas stored in square metres are converted to square feet using `1 m² = 10.7639104167 ft²`.

Balcony, wall, and exterior surface regions use the same wall-area formula. Pillar areas are calculated from exposed perimeter and height:

- Four sides with depth: `perimeter = 2 * (width + depth)`
- Four sides without depth: `perimeter = 4 * width`
- Two or more partial exposed sides: a partial perimeter is approximated from width and depth

```text
pillar area = max(0, perimeter * height - opening deductions)
```

Results are categorized, and the wall net area and deduplicated cladding total are aggregated for the report.

### Railing Length

For regions classified as railing, metal railing, glass railing, gate area, or roof edge:

- If a pixel length is available, `length = pixel_length * feet_per_pixel`.
- Otherwise, a directly entered width is used as the running length.
- The result is stored in running feet.
- Railing quantities may add a configurable length allowance before wastage is applied.

## Quantity and Cost Methodology

### Material Coverage

Coverage is expressed as the amount of area or length completed per material unit:

- Paint: square feet per litre
- Stone cladding, panels, textures: coverage ratio, normally `1.0` for direct square-foot mapping
- Railings: coverage ratio, normally `1.0` running foot per unit
- Tiles: tile dimensions in feet are converted to square feet per tile

### Number of Coats

Paint quantity uses the selected coat count:

```text
paint quantity (litres) = (area * coats) / coverage
```

The coat count is configurable and is included in the cost estimation line.

### Wastage

For most materials:

```text
base quantity = area_or_length / coverage
wastage quantity = base quantity * wastage_percentage / 100
final quantity = base quantity + wastage quantity
```

Paint applies its area and coat count first, then wastage. Tiles calculate the number of tiles from tile area and round upward to a whole tile. Railings first add the configurable allowance length.

### Material Rates

Material values are loaded from the catalogue and saved as a rate snapshot during assignment and estimation. Seed rates include configurable planning values such as:

- Exterior paint: ₹350/litre
- Stone cladding: ₹180/sq. ft.
- Wall tiles: ₹120/sq. ft.
- Texture finish: ₹90/sq. ft.
- Glass railing: ₹1,200/running ft.
- Metal railing: ₹700/running ft.
- Decorative panels: ₹240/sq. ft.

These are demonstration rates and can be edited in the database, catalogue API, or cost workspace.

### Labour Rates

The seeded catalogue includes a labour rate for each material. The estimate supports two labour methods:

- **Method A - Area/length:** `labour cost = area_or_length * labour_rate`
- **Method B - Quantity:** `labour cost = required_quantity * labour_rate`

The active line, material, coverage, wastage, coat count, and labour method can be overridden in the cost workspace.

### Total Cost Calculation

```text
material cost = required quantity * material rate
labour cost = selected labour basis * labour rate
line total = material cost + labour cost
category total = sum of line totals in that material category
grand total = sum of all category totals
```

Costs are rounded to two decimal places for presentation. Estimates can be recalculated live or saved for a specific design version.

## AI Integration

### Segmentation

Region segmentation is prompt-guided and does not require automatic building recognition:

- `heuristic_fallback` uses OpenCV GrabCut around user clicks or a bounding box.
- The optional `sam2` backend expects a pretrained SAM/SAM 2 checkpoint and runtime, but is an adapter hook rather than a trained custom model bundled with this repository.
- If a pretrained checkpoint is unavailable, dependencies are missing, or execution times out or runs out of memory, the system falls back to manual polygon drawing.
- Segmentation candidates remain normalized polygons that require user selection and confirmation.

### Image Generation

The default redesign preview is a local material mask overlay:

- Material textures or generated color swatches are blended into assigned region masks.
- Openings are excluded.
- The blend strength is configurable.

AI inpainting is optional and uses an external HTTP-compatible provider:

- The backend sends the original image, optional mask, prompt, and strength to `AI_INPAINTING_ENDPOINT_URL`.
- Authorization uses `AI_INPAINTING_API_KEY` on the server.
- The provider is not called unless both configuration values are present.
- Provider timeout or HTTP failures can return an error or fall back to the local overlay when fallback is enabled.

No pretrained image-generation model is bundled in the repository.

## Assumptions and Limitations

- Measurements derived from one image are approximate and are not substitutes for architectural or structural surveys.
- Objects on the same facade may use different depth or perspective scales. Perspective distortion can significantly affect width and height.
- Reference measurements assume the selected object and target plane are comparable and correctly measured.
- Polygon bounds do not automatically identify windows, wall depth, floor levels, or hidden surfaces.
- Opening deductions depend on manually entered areas or assumed linked opening regions.
- Pillar calculations assume a simplified perimeter model and may require on-site verification.
- AI segmentation is assistive and may include or miss pixels around boundaries.
- AI-generated previews are conceptual visualizations and may alter geometry, shadows, textures, or details.
- Local overlay previews are not a photorealistic construction simulation.
- Seed material rates, labour rates, coverage values, and wastage percentages are demonstration values, not verified contractor quotations.
- Railing, tile, and paint quantities may not include accessories, fasteners, primers, scaffolding, taxes, shipping, or special surface preparation unless entered separately.
- The report is advisory and does not constitute a binding BOQ or legal or structural construction document.

## Future Improvements

- Add calibrated camera intrinsics and perspective-correction controls.
- Support on-site LiDAR, survey plans, or laser-measured dimensions.
- Add multi-image and 360-degree facade reconstruction.
- Train or integrate a building-region segmentation model for roofs, walls, windows, doors, balconies, and railings.
- Add depth-estimation and automatic plane detection.
- Integrate live supplier and contractor rates by location.
- Add GST, tax, transport, scaffolding, contingency, and project-level overhead options.
- Support project templates, bill-of-quantities export, and Excel/CSV downloads.
- Add user authentication, role-based access, team collaboration, and cloud storage.
- Support line-item edits with persisted overrides and version history.
- Add production-grade inpainting providers with provider-specific response validation.
- Add more robust background jobs, progress tracking, retries, and caching for AI processing.
- Package the backend and frontend with Docker and add managed database support.