"""B2B ERP 라우터 패키지 — /customers, /products, /expenses, /sales, /purchases, /inventory."""
from fastapi import APIRouter

from app.api.v1.b2b import customers, expenses, inventory, products, purchases, sales

router = APIRouter()
router.include_router(customers.router)
router.include_router(products.router)
router.include_router(expenses.router)
router.include_router(sales.router)
router.include_router(purchases.router)
router.include_router(inventory.router)
