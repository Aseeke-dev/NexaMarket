from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.core.database import SessionLocal
from app.store.model import Product
from .schema import ProductOut
from typing import List
from app.core.logger import logger

router = APIRouter(prefix="/products", tags=["Marketplace Products"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/", response_model=List[ProductOut])
def get_all_products(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """Endpoint 1: Gets all products across the entire marketplace with pagination."""
    products = db.query(Product).offset(skip).limit(limit).all()
    return products


@router.get("/search", response_model=List[ProductOut])
def search_marketplace(
    q: str = Query(..., min_length=2, description="Search query string"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """
    Endpoint 2: Advanced Marketplace Search using PostgreSQL Full-Text Search.
    Combines 'name' and 'description' fields, stems them into tokens, 
    and ranks them by keyword density/relevance.
    """
    # 1. Combine name and description into a single text vector vector configuration
    search_vector = func.to_tsvector('english', Product.name + ' ' + func.coalesce(Product.description, ''))
    
    # 2. Parse the raw incoming query string cleanly into plain token keys
    search_query = func.plainto_tsquery('english', q)
    
    # 3. Query, match, and rank products by match relevance score (ts_rank)
    products = db.query(Product)\
        .filter(search_vector.op('@@')(search_query))\
        .order_by(desc(func.ts_rank(search_vector, search_query)))\
        .offset(skip)\
        .limit(limit)\
        .all()
        
    return products

@router.get("/category/{category_name}", response_model=List[ProductOut])
def get_products_by_category(
    category_name: str,
    skip: int = Query(0, ge=0, description="Number of items to skip for pagination"),
    limit: int = Query(20, ge=1, le=100, description="Max number of items to return per page"),
    db: Session = Depends(get_db)
):
    """
    Fetch all products belonging to a specific category across all stores.
    The category match is case-insensitive to handle variation gracefully.
    """
    # Using func.lower() handles variations like 'Electronics' vs 'electronics'
    products = db.query(Product)\
        .filter(func.lower(Product.category) == category_name.lower())\
        .offset(skip)\
        .limit(limit)\
        .all()
        
    # Optional: Return a clean 404 or empty list depending on your frontend needs.
    # Leaving it as an empty list [] is standard for search/filter results,
    # but logging it helps keep track of what users look for.
    logger.info(f"Category filtered: '{category_name}' - Found {len(products)} products.")
    
    return products