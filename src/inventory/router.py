"""Inventory API endpoints — admin stock management."""

from fastapi import APIRouter, Depends

from src.auth.dependencies import require_admin
from src.inventory.dependencies import get_inventory_service
from src.inventory.schemas import InventoryResponse, InventoryUpdate, LowStockItem
from src.inventory.service import InventoryService

router = APIRouter(prefix="/inventory", tags=["inventory"])


# NOTE: /low-stock must be registered BEFORE /{product_id} to avoid path conflict.
@router.get(
    "/low-stock",
    response_model=list[LowStockItem],
    dependencies=[Depends(require_admin)],
)
async def get_low_stock(
    service: InventoryService = Depends(get_inventory_service),
) -> list[LowStockItem]:
    """List products with available stock below their low-stock threshold (admin only)."""
    items = await service.get_low_stock_products()
    return [
        LowStockItem(
            product_id=inv.product_id,
            quantity=inv.quantity,
            reserved=inv.reserved,
            available=inv.available,
            low_stock_threshold=inv.low_stock_threshold,
        )
        for inv in items
    ]


@router.get(
    "/{product_id}",
    response_model=InventoryResponse,
    dependencies=[Depends(require_admin)],
)
async def get_inventory(
    product_id: int,
    service: InventoryService = Depends(get_inventory_service),
) -> InventoryResponse:
    """Get stock info for a product (admin only)."""
    inv = await service.get_stock(product_id)
    return InventoryResponse(
        product_id=inv.product_id,
        quantity=inv.quantity,
        reserved=inv.reserved,
        available=inv.available,
        low_stock_threshold=inv.low_stock_threshold,
    )


@router.put(
    "/{product_id}",
    response_model=InventoryResponse,
    dependencies=[Depends(require_admin)],
)
async def update_inventory(
    product_id: int,
    data: InventoryUpdate,
    service: InventoryService = Depends(get_inventory_service),
) -> InventoryResponse:
    """Update quantity and/or low-stock threshold for a product (admin only)."""
    inv = await service.update_stock(product_id, data)
    return InventoryResponse(
        product_id=inv.product_id,
        quantity=inv.quantity,
        reserved=inv.reserved,
        available=inv.available,
        low_stock_threshold=inv.low_stock_threshold,
    )
