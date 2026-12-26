from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.assignment import DesignVersion, MaterialAssignment

OPENING_REGION_TYPES = {"window", "door", "opening", "glazing"}


class AssignmentService:
    def __init__(self, db: Session):
        self.db = db

    def _get_project_or_404(self, project_id: int):
        from models.project import Project  # Align with existing model module

        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
        return project

    def _get_region_in_project(self, project_id: int, region_id: int):
        from models.region import Region

        region = (
            self.db.query(Region)
            .filter(Region.id == region_id, Region.project_id == project_id)
            .first()
        )
        if not region:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Region not found in this project",
            )
        return region

    def _get_material_or_404(self, material_id: int):
        from models.material import Material

        material = self.db.query(Material).filter(Material.id == material_id).first()
        if not material:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material not found")
        return material

    def ensure_default_version(self, project_id: int) -> DesignVersion:
        versions = (
            self.db.query(DesignVersion)
            .filter(DesignVersion.project_id == project_id)
            .order_by(DesignVersion.version_number.asc())
            .all()
        )
        if versions:
            active = next((v for v in versions if v.is_active), versions[0])
            if not active.is_active:
                active.is_active = True
                self.db.commit()
                self.db.refresh(active)
            return active

        v1 = DesignVersion(
            project_id=project_id,
            version_number=1,
            label="Design 1",
            is_active=True,
        )
        self.db.add(v1)
        self.db.commit()
        self.db.refresh(v1)
        return v1

    def _resolve_version(self, project_id: int, version_id: int | None) -> DesignVersion:
        active = self.ensure_default_version(project_id)
        if version_id is None:
            return active
        version = (
            self.db.query(DesignVersion)
            .filter(DesignVersion.id == version_id, DesignVersion.project_id == project_id)
            .first()
        )
        if not version:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Design version not found")
        return version

    def create_version(
        self,
        project_id: int,
        label: str | None = None,
        duplicate_from_version_id: int | None = None,
        set_active: bool = True,
    ) -> DesignVersion:
        self._get_project_or_404(project_id)
        existing = (
            self.db.query(DesignVersion)
            .filter(DesignVersion.project_id == project_id)
            .order_by(DesignVersion.version_number.desc())
            .all()
        )
        next_num = (existing[0].version_number + 1) if existing else 1
        final_label = (label or "").strip() or f"Design {next_num}"

        if set_active:
            for v in existing:
                v.is_active = False

        new_version = DesignVersion(
            project_id=project_id,
            version_number=next_num,
            label=final_label,
            is_active=set_active,
        )
        self.db.add(new_version)
        self.db.flush()

        if duplicate_from_version_id is not None:
            source = self._resolve_version(project_id, duplicate_from_version_id)
            source_rows = (
                self.db.query(MaterialAssignment)
                .filter(
                    MaterialAssignment.project_id == project_id,
                    MaterialAssignment.design_version_id == source.id,
                )
                .all()
            )
            for row in source_rows:
                self.db.add(
                    MaterialAssignment(
                        project_id=project_id,
                        design_version_id=new_version.id,
                        region_id=row.region_id,
                        material_id=row.material_id,
                        saved_material_rate=row.saved_material_rate,
                        saved_coverage=row.saved_coverage,
                        saved_labour_rate=row.saved_labour_rate,
                        saved_wastage_percentage=row.saved_wastage_percentage,
                        saved_unit=row.saved_unit,
                        override_opening_warning=row.override_opening_warning,
                    )
                )

        self.db.commit()
        self.db.refresh(new_version)
        return new_version

    def activate_version(self, project_id: int, version_id: int) -> DesignVersion:
        self._get_project_or_404(project_id)
        target = self._resolve_version(project_id, version_id)
        versions = (
            self.db.query(DesignVersion)
            .filter(DesignVersion.project_id == project_id)
            .all()
        )
        for v in versions:
            v.is_active = v.id == target.id
        self.db.commit()
        self.db.refresh(target)
        return target

    def upsert_assignment(
        self,
        project_id: int,
        region_id: int,
        material_id: int,
        design_version_id: int | None = None,
        allow_opening_override: bool = False,
    ) -> MaterialAssignment:
        self._get_project_or_404(project_id)
        region = self._get_region_in_project(project_id, region_id)
        material = self._get_material_or_404(material_id)
        version = self._resolve_version(project_id, design_version_id)

        region_type = (getattr(region, "region_type", "") or "").lower()
        is_opening = region_type in OPENING_REGION_TYPES
        if is_opening and not allow_opening_override:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Region '{region.name}' is an opening ({region_type}). "
                    "Pass allow_opening_override=true to assign a finish material."
                ),
            )

        assignment = (
            self.db.query(MaterialAssignment)
            .filter(
                MaterialAssignment.project_id == project_id,
                MaterialAssignment.design_version_id == version.id,
                MaterialAssignment.region_id == region.id,
            )
            .first()
        )

        rate = float(getattr(material, "rate", getattr(material, "unit_rate", 0.0)))
        coverage = float(getattr(material, "coverage_sqft_per_unit", getattr(material, "coverage", 1.0)))
        labour_rate = float(getattr(material, "labour_rate", 0.0))
        wastage = float(getattr(material, "wastage_percentage", 0.0))
        unit = getattr(material, "unit", "sqft")

        if assignment is None:
            assignment = MaterialAssignment(
                project_id=project_id,
                design_version_id=version.id,
                region_id=region.id,
                material_id=material.id,
                saved_material_rate=rate,
                saved_coverage=coverage,
                saved_labour_rate=labour_rate,
                saved_wastage_percentage=wastage,
                saved_unit=unit,
                override_opening_warning=is_opening and allow_opening_override,
            )
            self.db.add(assignment)
        else:
            assignment.material_id = material.id
            assignment.saved_material_rate = rate
            assignment.saved_coverage = coverage
            assignment.saved_labour_rate = labour_rate
            assignment.saved_wastage_percentage = wastage
            assignment.saved_unit = unit
            assignment.override_opening_warning = is_opening and allow_opening_override

        self.db.commit()
        self.db.refresh(assignment)
        return assignment

    def remove_assignment(
        self,
        project_id: int,
        region_id: int,
        design_version_id: int | None = None,
    ) -> None:
        self._get_project_or_404(project_id)
        version = self._resolve_version(project_id, design_version_id)
        deleted = (
            self.db.query(MaterialAssignment)
            .filter(
                MaterialAssignment.project_id == project_id,
                MaterialAssignment.design_version_id == version.id,
                MaterialAssignment.region_id == region_id,
            )
            .delete()
        )
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
        self.db.commit()

    def refresh_rates_from_catalogue(
        self,
        project_id: int,
        design_version_id: int | None = None,
        region_ids: list[int] | None = None,
    ) -> int:
        self._get_project_or_404(project_id)
        version = self._resolve_version(project_id, design_version_id)

        query = self.db.query(MaterialAssignment).filter(
            MaterialAssignment.project_id == project_id,
            MaterialAssignment.design_version_id == version.id,
        )
        if region_ids:
            query = query.filter(MaterialAssignment.region_id.in_(region_ids))

        rows = query.all()
        for row in rows:
            material = self._get_material_or_404(row.material_id)
            row.saved_material_rate = float(getattr(material, "rate", getattr(material, "unit_rate", 0.0)))
            row.saved_coverage = float(getattr(material, "coverage_sqft_per_unit", getattr(material, "coverage", 1.0)))
            row.saved_labour_rate = float(getattr(material, "labour_rate", 0.0))
            row.saved_wastage_percentage = float(getattr(material, "wastage_percentage", 0.0))
            row.saved_unit = getattr(material, "unit", "sqft")

        self.db.commit()
        return len(rows)
