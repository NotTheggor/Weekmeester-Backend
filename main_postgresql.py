"""
Enhanced FastAPI backend voor WeekPlanner
Met PostgreSQL, authenticatie, en alle nieuwe functionaliteiten
"""

from fastapi import FastAPI, Depends, HTTPException, status, File, UploadFile, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta
import os
import logging
from contextlib import asynccontextmanager

# Import our modules
try:
    from database_postgresql import get_db, db_manager, check_database_health
    from models_postgresql import *
    from auth import AuthManager, get_current_user
    from learning_engine import LearningEngine
    from image_scraper import ImageScraper
except ImportError as e:
    logging.warning(f"Some modules not available: {e}")
    # Fallback imports for development
    from database import get_session
    from models import Dish

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize components
auth_manager = AuthManager()
learning_engine = LearningEngine()
image_scraper = ImageScraper()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    logger.info("🚀 Starting WeekPlanner Enhanced Backend...")
    
    try:
        # Initialize database
        if hasattr(db_manager, 'create_tables'):
            db_manager.create_tables()
            logger.info("✅ Database tables verified")
        
        # Initialize learning engine
        learning_engine.initialize()
        logger.info("🧠 Learning engine initialized")
        
        # Start background tasks
        logger.info("🔄 Background tasks started")
        
    except Exception as e:
        logger.error(f"❌ Startup failed: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("⏹️ Shutting down WeekPlanner Backend...")

# Create FastAPI app
app = FastAPI(
    title="WeekPlanner Enhanced API",
    description="Enhanced WeekPlanner met PostgreSQL, AI learning, en gebruikersauthenticatie",
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security
security = HTTPBearer()

# Pydantic models
class UserCreate(BaseModel):
    email: EmailStr
    password: str
    voornaam: Optional[str] = None
    achternaam: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    email: str
    voornaam: Optional[str]
    achternaam: Optional[str]
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True

class ReceptCreate(BaseModel):
    title: str
    ingredients: Optional[str] = None
    instructions: Optional[str] = None
    difficulty_level: Optional[int] = None
    prep_time: Optional[int] = None
    cook_time: Optional[int] = None
    servings: Optional[int] = 4
    cuisine_type: Optional[str] = None
    season: Optional[str] = "all"
    meal_type: Optional[str] = "dinner"

class ReceptResponse(BaseModel):
    id: int
    title: str
    ingredients: Optional[str]
    instructions: Optional[str]
    difficulty_level: Optional[int]
    prep_time: Optional[int]
    cook_time: Optional[int]
    servings: int
    popularity_score: float
    created_at: datetime
    
    class Config:
        from_attributes = True

class FeedbackCreate(BaseModel):
    recept_id: int
    suggestie_type: str
    waarde: int  # -1 or 1
    context: Optional[Dict[str, Any]] = None
    session_id: Optional[str] = None

class CategoryCreate(BaseModel):
    naam: str
    beschrijving: Optional[str] = None
    color: Optional[str] = None
    icon: Optional[str] = None

# Health check endpoints
@app.get("/health")
async def health_check():
    """API health check"""
    db_health = await check_database_health()
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "database": db_health,
        "learning_engine": "active",
        "version": "2.0.0"
    }

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "WeekPlanner Enhanced API",
        "version": "2.0.0",
        "features": [
            "PostgreSQL database",
            "User authentication", 
            "AI learning system",
            "Recipe recommendations",
            "Favorites management",
            "Category system",
            "Image scraping",
            "Performance optimization"
        ]
    }

# Authentication endpoints
@app.post("/auth/register", response_model=UserResponse)
async def register_user(user_data: UserCreate, db: Session = Depends(get_db)):
    """Register new user"""
    try:
        user = auth_manager.create_user(db, user_data.dict())
        return UserResponse.from_orm(user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/auth/login")
async def login_user(login_data: UserLogin, db: Session = Depends(get_db)):
    """Login user and return JWT token"""
    try:
        token_data = auth_manager.authenticate_user(db, login_data.email, login_data.password)
        return token_data
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

@app.get("/auth/me", response_model=UserResponse)
async def get_current_user_info(current_user: Gebruiker = Depends(get_current_user)):
    """Get current user information"""
    return UserResponse.from_orm(current_user)

@app.post("/auth/refresh")
async def refresh_token(current_user: Gebruiker = Depends(get_current_user)):
    """Refresh JWT token"""
    return auth_manager.create_access_token({"sub": current_user.email})

# Recipe endpoints
@app.get("/recipes", response_model=List[ReceptResponse])
async def get_recipes(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    meal_type: Optional[str] = None,
    season: Optional[str] = None,
    difficulty: Optional[int] = None,
    current_user: Optional[Gebruiker] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get recipes with filtering and search"""
    query = db.query(Recept).filter(Recept.is_public == True, Recept.is_approved == True)
    
    if search:
        query = query.filter(
            or_(
                Recept.title.ilike(f"%{search}%"),
                Recept.ingredients.ilike(f"%{search}%")
            )
        )
    
    if meal_type:
        query = query.filter(Recept.meal_type == meal_type)
    
    if season:
        query = query.filter(or_(Recept.season == season, Recept.season == "all"))
    
    if difficulty:
        query = query.filter(Recept.difficulty_level == difficulty)
    
    recipes = query.order_by(Recept.popularity_score.desc()).offset(skip).limit(limit).all()
    
    # Log search for learning
    if current_user and search:
        learning_engine.log_search(current_user.id, search, len(recipes))
    
    return [ReceptResponse.from_orm(recipe) for recipe in recipes]

@app.get("/recipes/{recipe_id}", response_model=ReceptResponse)
async def get_recipe(
    recipe_id: int,
    current_user: Optional[Gebruiker] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get specific recipe"""
    recipe = db.query(Recept).filter(Recept.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
    
    # Check if user has access to private recipes
    if not recipe.is_public and (not current_user or recipe.created_by != current_user.id):
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Log view for learning
    if current_user:
        learning_engine.log_recipe_view(current_user.id, recipe_id)
    
    return ReceptResponse.from_orm(recipe)

@app.post("/recipes", response_model=ReceptResponse)
async def create_recipe(
    recipe_data: ReceptCreate,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create new recipe"""
    recipe = Recept(
        **recipe_data.dict(),
        created_by=current_user.id
    )
    db.add(recipe)
    db.commit()
    db.refresh(recipe)
    
    return ReceptResponse.from_orm(recipe)

# Favorites endpoints
@app.post("/favorites/{recipe_id}")
async def add_favorite(
    recipe_id: int,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add recipe to favorites"""
    # Check if recipe exists
    recipe = db.query(Recept).filter(Recept.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
    
    # Check if already favorited
    existing = db.query(Favoriet).filter(
        and_(Favoriet.gebruiker_id == current_user.id, Favoriet.recept_id == recipe_id)
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Recipe already in favorites")
    
    # Add favorite
    favorite = Favoriet(gebruiker_id=current_user.id, recept_id=recipe_id)
    db.add(favorite)
    db.commit()
    
    # Update recipe popularity
    update_recipe_popularity(recipe_id)
    
    # Log for learning
    learning_engine.log_favorite_action(current_user.id, recipe_id, "add")
    
    return {"message": "Recipe added to favorites"}

@app.delete("/favorites/{recipe_id}")
async def remove_favorite(
    recipe_id: int,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove recipe from favorites"""
    favorite = db.query(Favoriet).filter(
        and_(Favoriet.gebruiker_id == current_user.id, Favoriet.recept_id == recipe_id)
    ).first()
    
    if not favorite:
        raise HTTPException(status_code=404, detail="Favorite not found")
    
    db.delete(favorite)
    db.commit()
    
    # Update recipe popularity
    update_recipe_popularity(recipe_id)
    
    # Log for learning
    learning_engine.log_favorite_action(current_user.id, recipe_id, "remove")
    
    return {"message": "Recipe removed from favorites"}

@app.get("/favorites")
async def get_favorites(
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user's favorite recipes"""
    favorites = db.query(Favoriet).filter(Favoriet.gebruiker_id == current_user.id).all()
    recipe_ids = [fav.recept_id for fav in favorites]
    
    if not recipe_ids:
        return []
    
    recipes = db.query(Recept).filter(Recept.id.in_(recipe_ids)).all()
    return [ReceptResponse.from_orm(recipe) for recipe in recipes]

# Feedback endpoints
@app.post("/feedback")
async def submit_feedback(
    feedback_data: FeedbackCreate,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Submit feedback on recipe suggestions"""
    feedback = Feedback(
        gebruiker_id=current_user.id,
        **feedback_data.dict()
    )
    db.add(feedback)
    db.commit()
    
    # Update recipe popularity
    update_recipe_popularity(feedback_data.recept_id)
    
    # Process feedback for learning
    learning_engine.process_feedback(current_user.id, feedback_data.dict())
    
    return {"message": "Feedback submitted successfully"}

# Recommendations endpoints
@app.get("/recommendations/seasonal")
async def get_seasonal_recommendations(
    month: Optional[int] = None,
    limit: int = 10,
    current_user: Optional[Gebruiker] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get seasonal recipe recommendations"""
    if not month:
        month = datetime.now().month
    
    recommendations = learning_engine.get_seasonal_recommendations(
        user_id=current_user.id if current_user else None,
        month=month,
        limit=limit
    )
    
    return recommendations

@app.get("/recommendations/personalized")
async def get_personalized_recommendations(
    limit: int = 10,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get personalized recipe recommendations"""
    recommendations = learning_engine.get_personalized_recommendations(
        user_id=current_user.id,
        limit=limit
    )
    
    return recommendations

@app.get("/recommendations/similar/{recipe_id}")
async def get_similar_recipes(
    recipe_id: int,
    limit: int = 5,
    current_user: Optional[Gebruiker] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get similar recipes based on ingredients and characteristics"""
    similar_recipes = learning_engine.get_similar_recipes(
        recipe_id=recipe_id,
        user_id=current_user.id if current_user else None,
        limit=limit
    )
    
    return similar_recipes

# Categories endpoints
@app.get("/categories")
async def get_categories(
    include_system: bool = True,
    current_user: Optional[Gebruiker] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get available categories"""
    query = db.query(Categorie)
    
    if include_system:
        if current_user:
            query = query.filter(
                or_(
                    Categorie.is_system_category == True,
                    Categorie.created_by == current_user.id
                )
            )
        else:
            query = query.filter(Categorie.is_system_category == True)
    elif current_user:
        query = query.filter(Categorie.created_by == current_user.id)
    else:
        return []
    
    return query.all()

@app.post("/categories")
async def create_category(
    category_data: CategoryCreate,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create new category"""
    category = Categorie(
        **category_data.dict(),
        created_by=current_user.id
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    
    return category

# Analytics endpoints
@app.get("/analytics/user-insights")
async def get_user_insights(
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user behavior insights"""
    insights = learning_engine.get_user_insights(current_user.id)
    return insights

@app.get("/analytics/recipe-stats/{recipe_id}")
async def get_recipe_analytics(
    recipe_id: int,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get analytics for a specific recipe"""
    # Check if user owns the recipe
    recipe = db.query(Recept).filter(Recept.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
    
    if recipe.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    stats = learning_engine.get_recipe_analytics(recipe_id)
    return stats

# Privacy & Transparency endpoints
@app.get("/privacy/data-collection")
async def get_privacy_info(current_user: Gebruiker = Depends(get_current_user)):
    """Get information about data collection and usage"""
    return {
        "data_types_collected": [
            "Recipe views and interactions",
            "Search queries",
            "Portion adjustments", 
            "Seasonal preferences",
            "Cuisine preferences",
            "Feedback on suggestions"
        ],
        "usage_purposes": [
            "Personalized recipe recommendations",
            "Seasonal suggestions",
            "Portion size optimization",
            "Community-based learning"
        ],
        "user_controls": [
            "Disable data collection",
            "Disable personalized suggestions", 
            "Disable community learning contributions",
            "Export personal data",
            "Delete account and data"
        ],
        "current_settings": current_user.privacy_settings
    }

@app.put("/privacy/settings")
async def update_privacy_settings(
    settings: Dict[str, bool],
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update user privacy settings"""
    current_user.privacy_settings = settings
    db.commit()
    return {"message": "Privacy settings updated"}

# Background tasks
@app.post("/admin/scrape-images")
async def scrape_recipe_images(
    background_tasks: BackgroundTasks,
    current_user: Gebruiker = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Scrape images for recipes (admin only)"""
    # Note: In a real app, you'd check for admin privileges
    background_tasks.add_task(image_scraper.scrape_missing_images)
    return {"message": "Image scraping started in background"}

# Legacy compatibility
@app.get("/dishes")
async def get_dishes_legacy(db: Session = Depends(get_db)):
    """Legacy endpoint for dishes (backwards compatibility)"""
    try:
        # Try new PostgreSQL models first
        recipes = db.query(Recept).filter(
            Recept.is_public == True,
            Recept.is_approved == True
        ).limit(100).all()
        
        # Convert to legacy format
        dishes = []
        for recipe in recipes:
            dishes.append({
                "id": recipe.id,
                "title": recipe.title,
                "ingredients": recipe.ingredients or "",
                "description": recipe.instructions or ""
            })
        
        return dishes
    except Exception as e:
        logger.warning(f"PostgreSQL query failed, trying SQLite fallback: {e}")
        # Fallback to old SQLite for development
        try:
            from models import Dish
            dishes = db.query(Dish).all()
            return [{"id": d.id, "title": d.title, "ingredients": d.ingredients} for d in dishes]
        except:
            return []

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main_postgresql:app",
        host="127.0.0.1",
        port=8002,
        reload=True,
        log_level="info"
    )