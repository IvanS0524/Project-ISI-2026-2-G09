from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base
from backend.models.enums import EstadoComision, EstadoViaje


class Viaje(Base):
    """Modelo ORM que representa la tabla 'viaje' en PostgreSQL (DSS05P y DSS06P)."""

    __tablename__ = "viaje"
    __table_args__ = (
        CheckConstraint("precio_final >= 0", name="viaje_precio_final_check"),
        CheckConstraint(
            "estado IN ('SOLICITADO', 'ACEPTADO', 'EN_CURSO', 'COMPLETADO', 'CANCELADO')",
            name="viaje_estado_check",
        ),
        CheckConstraint(
            "fecha_hora_fin IS NULL OR fecha_hora_fin >= fecha_hora_inicio",
            name="chk_fechas_viaje",
        ),
    )

    id_viaje: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    fecha_hora_inicio: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )
    fecha_hora_fin: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )
    precio_final: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=EstadoViaje.SOLICITADO.value,
        server_default="SOLICITADO",
    )
    id_oferta: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("oferta.id_oferta", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )

    # Relación 1:1 con la Oferta seleccionada y con su Comisión histórica
    oferta: Mapped["Oferta"] = relationship("Oferta")
    comision: Mapped[Optional["Comision"]] = relationship(
        "Comision", back_populates="viaje", uselist=False
    )

    @property
    def comision_porcentaje(self) -> Optional[Decimal]:
        """Retorna el porcentaje histórico aplicado al viaje, si existe comisión."""
        if self.comision is None:
            return None
        return self.comision.porcentaje_aplicado

    @property
    def comision_estado(self) -> Optional[str]:
        """Retorna el estado de la comisión asociada al viaje."""
        if self.comision is None:
            return None
        return self.comision.estado

    @property
    def comision_monto(self) -> Decimal:
        """Retorna el monto histórico de comisión del viaje (0.00 si no existe o está ANULADA)."""
        if self.comision is None:
            return Decimal("0.00")
        estado_com = (
            self.comision.estado.value
            if isinstance(self.comision.estado, EstadoComision)
            else str(self.comision.estado or "").upper()
        )
        if estado_com == EstadoComision.ANULADA.value:
            return Decimal("0.00")
        return self.comision.calcular_comision(self.precio_final)