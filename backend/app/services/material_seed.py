from sqlalchemy.orm import Session

from app.models.material import Material

SEED_MATERIALS: list[dict] = [
    {
        "id": "mat-paint-exterior-01",
        "name": "Exterior Paint",
        "category": "Paint",
        "description": "Weather-resistant acrylic emulsion for low-rise exterior facades.",
        "unit": "Litre",
        "coverage_per_unit": 100.0,  # 100 sq. ft. / litre
        "material_rate": 350.0,      # ₹350 / litre (demo value)
        "labour_rate": 18.0,
        "wastage_percentage": 8.0,
        "preview_image": "/assets/sample_data/materials/exterior-paint.jpg",
    },
    {
        "id": "mat-stone-cladding-01",
        "name": "Stone Cladding",
        "category": "Stone Cladding",
        "description": "Natural split-face stone cladding for accent walls and plinths.",
        "unit": "sq. ft.",
        "coverage_per_unit": 1.0,
        "material_rate": 180.0,
        "labour_rate": 65.0,
        "wastage_percentage": 10.0,
        "preview_image": "/assets/sample_data/materials/stone-cladding.jpg",
    },
    {
        "id": "mat-tiles-wall-01",
        "name": "Wall Tiles",
        "category": "Tiles",
        "description": "Vitrified exterior wall tiles with low water absorption.",
        "unit": "sq. ft.",
        "coverage_per_unit": 1.0,
        "material_rate": 120.0,
        "labour_rate": 45.0,
        "wastage_percentage": 7.0,
        "preview_image": "/assets/sample_data/materials/wall-tiles.jpg",
    },
    {
        "id": "mat-texture-finish-01",
        "name": "Texture Finish",
        "category": "Texture Finish",
        "description": "Architectural exterior roller/trowel coat masking minor plaster undulations.",
        "unit": "sq. ft.",
        "coverage_per_unit": 1.0,
        "material_rate": 90.0,
        "labour_rate": 28.0,
        "wastage_percentage": 8.0,
        "preview_image": "/assets/sample_data/materials/texture-finish.jpg",
    },
    {
        "id": "mat-glass-railing-01",
        "name": "Glass Railing",
        "category": "Glass Railing",
        "description": "Toughened balcony balustrade glass with channel hardware.",
        "unit": "Running ft.",
        "coverage_per_unit": 1.0,
        "material_rate": 1200.0,
        "labour_rate": 250.0,
        "wastage_percentage": 5.0,
        "preview_image": "/assets/sample_data/materials/glass-railing.jpg",
    },
    {
        "id": "mat-metal-railing-01",
        "name": "Metal Railing",
        "category": "Metal Railing",
        "description": "Powder-coated mild steel / aluminum balcony and parapet railing.",
        "unit": "Running ft.",
        "coverage_per_unit": 1.0,
        "material_rate": 700.0,
        "labour_rate": 160.0,
        "wastage_percentage": 5.0,
        "preview_image": "/assets/sample_data/materials/metal-railing.jpg",
    },
    {
        "id": "mat-panels-decorative-01",
        "name": "Exterior Decorative Panels",
        "category": "Panels",
        "description": "Fiber-cement or WPC louver/baffle facade panels for elevation highlights.",
        "unit": "sq. ft.",
        "coverage_per_unit": 1.0,
        "material_rate": 240.0,
        "labour_rate": 55.0,
        "wastage_percentage": 8.0,
        "preview_image": "/assets/sample_data/materials/decorative-panels.jpg",
    },
]


def seed_materials(db: Session) -> int:
    """Idempotently inserts missing seed materials; never overwrites user edits."""
    inserted = 0
    existing_ids = {
        row[0] for row in db.query(Material.id).filter(
            Material.id.in_([item["id"] for item in SEED_MATERIALS])
        ).all()
    }

    for item in SEED_MATERIALS:
        if item["id"] in existing_ids:
            continue
        db.add(Material(**item))
        inserted += 1

    if inserted:
        db.commit()
    return inserted
