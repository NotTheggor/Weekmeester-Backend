from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from database import SessionLocal, engine
from models import Base, Dish, WeekMenu, Ingredient, IngredientMeta, User, WeekPlan, WeekPlanItem
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel
from classifier import is_recept, classificeer_maaltijd
from models import Recipe
import re
from sqlalchemy.sql import func
import os

from ingredient_utils import canonicalize_ingredient, fuzzy_match, tokenize_text
import logging

app = FastAPI()

# HTTPS Security Headers voor productie
@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    
    # Alleen HTTPS security headers toevoegen in productie
    if os.environ.get("PORT"):  # Railway/Render productie detectie
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    
    return response

# Trusted Host middleware voor productie
if os.environ.get("PORT"):
    # Allow Railway default domain and custom domain
    allowed_hosts = [
        "*.up.railway.app", 
        "api.weekmeester.nl",
        "backend.weekmeester.nl",
        "localhost"
    ]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

# Root endpoint for health check
@app.get("/")
def read_root():
    is_production = bool(os.environ.get("PORT"))
    return {
        "message": "WeekMenu API is running!",
        "status": "healthy",
        "https": is_production,
        "environment": "production" if is_production else "development"
    }

# CORS voor frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    logger.debug("Fetching statistics from the database...")
    try:
        """Return statistics: counts per recipe category, most used ingredients, popular recipes and timeline of added recipes."""
        # 1) Recipes per category
        cat_counts = {}
        rows = db.query(Recipe.classification, func.count(Recipe.id)).group_by(Recipe.classification).all()
        for cls, cnt in rows:
            cat_counts[cls or 'onbekend'] = cnt

        # 2) Most used ingredients (aggregate from Dish.ingredients)
        ingredient_counts = {}
        dishes = db.query(Dish).all()
        for d in dishes:
            if not d.ingredients:
                continue
            for line in d.ingredients.split('\n'):
                ing = canonicalize_ingredient(line)
                if not ing:
                    continue
                ingredient_counts[ing] = ingredient_counts.get(ing, 0) + 1
        top_ingredients = sorted(ingredient_counts.items(), key=lambda x: x[1], reverse=True)[:50]

        # 3) Popular recipes: proxy by number of WeekPlanItem references to Dish
        popular = []
        try:
            # join weekplan_items with dishes
            from sqlalchemy import func as sa_func
            q = db.query(Dish.id, Dish.name, sa_func.count(WeekPlanItem.id).label('uses'))\
                .outerjoin(WeekPlanItem, WeekPlanItem.dish_id == Dish.id)\
                .group_by(Dish.id)\
                .order_by(sa_func.count(WeekPlanItem.id).desc())\
                .limit(20)
            for did, name, uses in q:
                popular.append({'dish_id': did, 'name': name, 'uses': uses})
        except Exception:
            popular = []

        # 4) Timeline of added recipes (per day)
        timeline = []
        try:
            rows = db.query(func.strftime('%Y-%m-%d', Recipe.created_at), func.count(Recipe.id)).group_by(func.strftime('%Y-%m-%d', Recipe.created_at)).order_by(func.strftime('%Y-%m-%d', Recipe.created_at)).all()
            for day, cnt in rows:
                timeline.append({'date': day, 'count': cnt})
        except Exception:
            # fallback: empty timeline
            timeline = []

        logger.debug("Statistics fetched successfully.")
        return {
            'categories': cat_counts,
            'top_ingredients': [{'ingredient': k, 'count': v} for k, v in top_ingredients],
            'popular_dishes': popular,
            'recipe_timeline': timeline
        }
    except Exception as e:
        logger.error(f"Error fetching statistics: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

class DishCreate(BaseModel):
    name: str
    description: str = ""
    ingredients: str = ""
    servings: int = 1

# Weekplan Pydantic models
class WeekPlanItemCreate(BaseModel):
    dish_id: int
    day_of_week: int  # 0=maandag, 6=zondag
    servings: int = 4
    notes: Optional[str] = None

class WeekPlanItemResponse(BaseModel):
    id: int
    dish_id: int
    day_of_week: int
    servings: int
    notes: Optional[str]
    dish: Optional[dict] = None  # Will include dish details
    
    class Config:
        from_attributes = True

class WeekPlanCreate(BaseModel):
    name: str
    description: Optional[str] = None
    start_date: datetime
    items: List[WeekPlanItemCreate] = []

class WeekPlanUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    items: Optional[List[WeekPlanItemCreate]] = None

class WeekPlanResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    user_id: Optional[int]
    start_date: datetime
    created_at: datetime
    updated_at: datetime
    is_active: bool
    items: List[WeekPlanItemResponse] = []
    
    class Config:
        from_attributes = True

class ShoppingListResponse(BaseModel):
    weekplan_id: int
    weekplan_name: str
    ingredients: List[str]
    total_servings: int


# --- Recipe API ---
class RecipeCreate(BaseModel):
    text: str
    user_id: Optional[int] = None


class RecipeResponse(BaseModel):
    id: int
    original_text: str
    classification: Optional[str]
    user_id: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True


@app.post("/recipes", response_model=RecipeResponse)
def create_recipe(payload: RecipeCreate, db: Session = Depends(get_db)):
    text = payload.text or ""
    if not is_recept(text):
        raise HTTPException(status_code=400, detail="Ingevoerde tekst lijkt geen recept te zijn")

    classification = classificeer_maaltijd(text)

    rec = Recipe(
        original_text=text,
        classification=classification,
        user_id=payload.user_id
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


@app.get("/recipes", response_model=List[RecipeResponse])
def list_recipes(limit: int = 100, db: Session = Depends(get_db)):
    rows = db.query(Recipe).order_by(Recipe.created_at.desc()).limit(limit).all()
    return rows

# CRUD voor gerechten - MET PAGINERING
@app.get("/dishes")
def get_dishes(search: str = "", limit: int = 100, offset: int = 0, db: Session = Depends(get_db)):
    try:
        # Basis query
        query = db.query(Dish)
        
        # Zoekfilter toepassen als er een zoekterm is
        if search.strip():
            search_term = f"%{search.strip()}%"
            query = query.filter(Dish.name.ilike(search_term))
        
        # Totaal aantal gerechten tellen (voor paginering)
        total = query.count()
        
        # Paginering toepassen
        dishes = query.offset(offset).limit(limit).all()
        
        # Response in het formaat dat frontend verwacht
        return {
            "dishes": dishes,
            "total": total,
            "limit": limit,
            "offset": offset
        }
    except Exception as e:
        print(f"Fout bij ophalen gerechten: {e}")
        raise HTTPException(status_code=500, detail=f"Interne serverfout: {str(e)}")


@app.get("/search")
def search_dishes(
    q: str = "",
    ingredients: str = "",  # comma-separated ingredient keywords
    category: str = "",
    max_prep_time: int | None = None,
    difficulty: str = "",
    fuzzy: bool = True,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Smart search: filter by ingredients, category, prep_time, difficulty and fuzzy-match terms."""
    try:
        query = db.query(Dish)

        # basic filters
        if category:
            query = query.filter(Dish.category == category)
        if difficulty:
            query = query.filter(Dish.difficulty == difficulty)
        if max_prep_time is not None:
            query = query.filter(Dish.prep_time <= max_prep_time)

        candidates = query.limit(1000).all()  # fetch a reasonable candidate set

        results = []
        q_terms = [t for t in tokenize_text(q)] if q else []
        ing_terms = [canonicalize_ingredient(i) for i in ingredients.split(',') if i.strip()]

        for d in candidates:
            score = 0
            combined = ' '.join(filter(None, [d.name or '', d.ingredients or '']))

            # exact substring checks
            if q:
                if q.lower() in combined.lower():
                    score += 3
                elif fuzzy and fuzzy_match(q, combined):
                    score += 2

            # ingredients filter: all provided ingredients must match fuzzily
            ok_ing = True
            for it in ing_terms:
                if it == '':
                    continue
                if it in (d.ingredients or '').lower():
                    score += 2
                elif fuzzy and fuzzy_match(it, d.ingredients or ''):
                    score += 1
                else:
                    ok_ing = False
                    break
            if not ok_ing:
                continue

            # category/difficulty/prep_time already filtered
            if score <= 0 and q:
                # no match
                continue

            results.append((score, d))

        results.sort(key=lambda x: x[0], reverse=True)
        return [r[1] for r in results[:limit]]

    except Exception as e:
        print('Search error', e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get('/suggestions')
def suggestions(time: str | None = None, limit: int = 6, db: Session = Depends(get_db)):
    """Return suggestions based on time of day. Optional `time` param (HH:MM) to override server time."""
    import datetime as _dt
    try:
        if time:
            hh, mm = [int(x) for x in time.split(':')]
            now = _dt.time(hh, mm)
        else:
            now = _dt.datetime.now().time()

        # decide categories
        if now.hour < 11:
            wanted = ['ontbijt']
        elif now.hour < 15:
            wanted = ['lunch']
        else:
            wanted = ['hoofdgerecht', 'nagerecht']

        results = []
        # Prefer Dish entries by category
        for cat in wanted:
            q = db.query(Dish).filter(Dish.category == cat).limit(limit).all()
            for d in q:
                results.append({'type': 'dish', 'category': cat, 'item': d})

        # Also include recent recipes classified in those categories
        recs = db.query(Recipe).filter(Recipe.classification.in_(wanted)).order_by(Recipe.created_at.desc()).limit(limit).all()
        for r in recs:
            results.append({'type': 'recipe', 'category': r.classification, 'item': r})

        # Trim to requested limit
        return results[:limit]
    except Exception as e:
        print('Suggestions error', e)
        raise HTTPException(status_code=500, detail=str(e))


class FeedbackCreate(BaseModel):
    new_classification: str
    keywords: Optional[list[str]] = None


@app.post('/recipes/{recipe_id}/feedback')
def submit_feedback(recipe_id: int, payload: FeedbackCreate, db: Session = Depends(get_db)):
    # find recipe
    rec = db.query(Recipe).filter(Recipe.id == recipe_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail='Recipe not found')
    old = rec.classification
    # store feedback
    from models import Feedback as FeedbackModel
    fb = FeedbackModel(recipe_id=recipe_id, old_classification=old, new_classification=payload.new_classification)
    db.add(fb)
    # update recipe classification
    rec.classification = payload.new_classification
    db.commit()

    # optionally add keywords to classifier DB
    if payload.keywords:
        import classifier as classifier_module
        for kw in payload.keywords:
            classifier_module.add_keyword_feedback(payload.new_classification, kw)

    return {'ok': True, 'recipe_id': recipe_id, 'old': old, 'new': payload.new_classification}

# Eenvoudige fallback endpoint voor compatibiliteit
@app.get("/dishes-simple")
def get_dishes_simple(db: Session = Depends(get_db)):
    try:
        # Gewoon de eerste 50 gerechten ophalen, geen complexe queries
        dishes = db.query(Dish).limit(50).all()
        print(f"Opgehaald: {len(dishes)} gerechten")
        return dishes
    except Exception as e:
        print(f"Fout bij ophalen gerechten (simple): {e}")
        raise HTTPException(status_code=500, detail=f"Interne serverfout: {str(e)}")

@app.get("/dishes/{dish_id}")
def get_dish(dish_id: int, db: Session = Depends(get_db)):
    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if not dish:
        raise HTTPException(status_code=404, detail="Gerecht niet gevonden")
    return dish

@app.get("/dishes-names")
def get_dish_names(search: str = "", limit: int = 50, db: Session = Depends(get_db)):
    """Snelle endpoint voor alleen gerecht namen (voor autocomplete)"""
    try:
        query = db.query(Dish.name)
        if search:
            query = query.filter(Dish.name.contains(search))
        names = query.limit(limit).all()
        return [name[0] for name in names]
    except Exception as e:
        print(f"Fout bij ophalen gerecht namen: {e}")
        raise HTTPException(status_code=500, detail="Interne serverfout")

@app.post("/dishes")
def create_dish(dish: DishCreate, db: Session = Depends(get_db)):
    # Check of naam al bestaat
    existing = db.query(Dish).filter(Dish.name == dish.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Gerecht met deze naam bestaat al.")
    db_dish = Dish(
        name=dish.name,
        description=dish.description,
        ingredients=dish.ingredients,
        servings=dish.servings
    )
    db.add(db_dish)
    db.commit()
    db.refresh(db_dish)
    return db_dish

@app.delete("/dishes/{dish_id}")
def delete_dish(dish_id: int, db: Session = Depends(get_db)):
    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if not dish:
        raise HTTPException(status_code=404, detail="Gerecht niet gevonden")
    db.delete(dish)
    db.commit()
    return {"ok": True}


class DishUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    ingredients: Optional[str] = None
    servings: Optional[int] = None


@app.put('/dishes/{dish_id}')
def update_dish(dish_id: int, payload: DishUpdate, db: Session = Depends(get_db)):
    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if not dish:
        raise HTTPException(status_code=404, detail='Dish not found')

    if payload.name is not None:
        dish.name = payload.name
    if payload.description is not None:
        dish.description = payload.description
    if payload.ingredients is not None:
        dish.ingredients = payload.ingredients
    if payload.servings is not None:
        dish.servings = payload.servings

    try:
        db.add(dish)
        db.commit()
        db.refresh(dish)
    except Exception as e:
        logger.error(f'Error updating dish {dish_id}: {e}')
        raise HTTPException(status_code=500, detail='Error updating dish')

    return dish

# CRUD voor weekmenu's
@app.get("/weekmenus")
def get_weekmenus(db: Session = Depends(get_db)):
    return db.query(WeekMenu).all()

@app.post("/weekmenus")
def create_weekmenu(
    name: str,
    monday_id: int,
    tuesday_id: int,
    wednesday_id: int,
    thursday_id: int,
    friday_id: int,
    saturday_id: int,
    sunday_id: int,
    db: Session = Depends(get_db),
):
    weekmenu = WeekMenu(
        name=name,
        monday_id=monday_id,
        tuesday_id=tuesday_id,
        wednesday_id=wednesday_id,
        thursday_id=thursday_id,
        friday_id=friday_id,
        saturday_id=saturday_id,
        sunday_id=sunday_id,
    )
    db.add(weekmenu)
    db.commit()
    db.refresh(weekmenu)
    return weekmenu

@app.get("/weekmenus/{weekmenu_id}")
def get_weekmenu(weekmenu_id: int, db: Session = Depends(get_db)):
    weekmenu = db.query(WeekMenu).filter(WeekMenu.id == weekmenu_id).first()
    if not weekmenu:
        raise HTTPException(status_code=404, detail="Weekmenu niet gevonden")
    return weekmenu

@app.delete("/weekmenus/{weekmenu_id}")
def delete_weekmenu(weekmenu_id: int, db: Session = Depends(get_db)):
    weekmenu = db.query(WeekMenu).filter(WeekMenu.id == weekmenu_id).first()
    if not weekmenu:
        raise HTTPException(status_code=404, detail="Weekmenu niet gevonden")
    db.delete(weekmenu)
    db.commit()
    return {"ok": True}


# ===== NIEUWE WEEKPLAN API ENDPOINTS =====

@app.get("/weekplans", response_model=List[WeekPlanResponse])
def get_weekplans(
    user_id: Optional[int] = None,
    include_guest: bool = True,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """Haal weekplannen op, optioneel gefilterd op user_id"""
    try:
        query = db.query(WeekPlan)
        
        if user_id is not None:
            query = query.filter(WeekPlan.user_id == user_id)
        elif not include_guest:
            # Alleen weekplannen met user_id
            query = query.filter(WeekPlan.user_id.isnot(None))
        
        weekplans = query.filter(WeekPlan.is_active == True)\
                        .order_by(WeekPlan.start_date.desc())\
                        .limit(limit).all()
        
        # Load items and dish details for each weekplan
        result = []
        for weekplan in weekplans:
            items = []
            for item in weekplan.items:
                dish_data = {
                    "id": item.dish.id,
                    "name": item.dish.name,
                    "description": item.dish.description,
                    "ingredients": item.dish.ingredients,
                    "servings": item.dish.servings
                } if item.dish else None
                
                items.append({
                    "id": item.id,
                    "dish_id": item.dish_id,
                    "day_of_week": item.day_of_week,
                    "servings": item.servings,
                    "notes": item.notes,
                    "dish": dish_data
                })
            
            result.append({
                "id": weekplan.id,
                "name": weekplan.name,
                "description": weekplan.description,
                "user_id": weekplan.user_id,
                "start_date": weekplan.start_date,
                "created_at": weekplan.created_at,
                "updated_at": weekplan.updated_at,
                "is_active": weekplan.is_active,
                "items": items
            })
        
        return result
        
    except Exception as e:
        print(f"Error getting weekplans: {e}")
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.get("/weekplans/{weekplan_id}", response_model=WeekPlanResponse)
def get_weekplan(weekplan_id: int, db: Session = Depends(get_db)):
    """Haal een specifiek weekplan op met alle details"""
    weekplan = db.query(WeekPlan).filter(
        WeekPlan.id == weekplan_id,
        WeekPlan.is_active == True
    ).first()
    
    if not weekplan:
        raise HTTPException(status_code=404, detail="Weekplan niet gevonden")
    
    # Build response with dish details
    items = []
    for item in weekplan.items:
        dish_data = {
            "id": item.dish.id,
            "name": item.dish.name,
            "description": item.dish.description,
            "ingredients": item.dish.ingredients,
            "servings": item.dish.servings
        } if item.dish else None
        
        items.append({
            "id": item.id,
            "dish_id": item.dish_id,
            "day_of_week": item.day_of_week,
            "servings": item.servings,
            "notes": item.notes,
            "dish": dish_data
        })
    
    return {
        "id": weekplan.id,
        "name": weekplan.name,
        "description": weekplan.description,
        "user_id": weekplan.user_id,
        "start_date": weekplan.start_date,
        "created_at": weekplan.created_at,
        "updated_at": weekplan.updated_at,
        "is_active": weekplan.is_active,
        "items": items
    }

@app.post("/weekplans", response_model=WeekPlanResponse)
def create_weekplan(weekplan_data: WeekPlanCreate, db: Session = Depends(get_db)):
    """Maak een nieuw weekplan aan"""
    try:
        # Create weekplan
        new_weekplan = WeekPlan(
            name=weekplan_data.name,
            description=weekplan_data.description,
            start_date=weekplan_data.start_date,
            user_id=None  # Voor nu geen user ondersteuning, later uit te breiden
        )
        
        db.add(new_weekplan)
        db.flush()  # Get the ID
        
        # Add items
        for item_data in weekplan_data.items:
            # Verify dish exists
            dish = db.query(Dish).filter(Dish.id == item_data.dish_id).first()
            if not dish:
                raise HTTPException(status_code=400, detail=f"Gerecht met ID {item_data.dish_id} niet gevonden")
            
            new_item = WeekPlanItem(
                weekplan_id=new_weekplan.id,
                dish_id=item_data.dish_id,
                day_of_week=item_data.day_of_week,
                servings=item_data.servings,
                notes=item_data.notes
            )
            db.add(new_item)
        
        db.commit()
        db.refresh(new_weekplan)
        
        # Return created weekplan
        return get_weekplan(new_weekplan.id, db)
        
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        print(f"Error creating weekplan: {e}")
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.put("/weekplans/{weekplan_id}", response_model=WeekPlanResponse)
def update_weekplan(
    weekplan_id: int, 
    weekplan_data: WeekPlanUpdate, 
    db: Session = Depends(get_db)
):
    """Update een bestaand weekplan"""
    weekplan = db.query(WeekPlan).filter(
        WeekPlan.id == weekplan_id,
        WeekPlan.is_active == True
    ).first()
    
    if not weekplan:
        raise HTTPException(status_code=404, detail="Weekplan niet gevonden")
    
    try:
        # Update weekplan fields
        if weekplan_data.name is not None:
            weekplan.name = weekplan_data.name
        if weekplan_data.description is not None:
            weekplan.description = weekplan_data.description
        
        # Update items if provided
        if weekplan_data.items is not None:
            # Remove existing items
            db.query(WeekPlanItem).filter(WeekPlanItem.weekplan_id == weekplan_id).delete()
            
            # Add new items
            for item_data in weekplan_data.items:
                # Verify dish exists
                dish = db.query(Dish).filter(Dish.id == item_data.dish_id).first()
                if not dish:
                    raise HTTPException(status_code=400, detail=f"Gerecht met ID {item_data.dish_id} niet gevonden")
                
                new_item = WeekPlanItem(
                    weekplan_id=weekplan_id,
                    dish_id=item_data.dish_id,
                    day_of_week=item_data.day_of_week,
                    servings=item_data.servings,
                    notes=item_data.notes
                )
                db.add(new_item)
        
        weekplan.updated_at = datetime.now()
        db.commit()
        
        return get_weekplan(weekplan_id, db)
        
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        print(f"Error updating weekplan: {e}")
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.delete("/weekplans/{weekplan_id}")
def delete_weekplan(weekplan_id: int, db: Session = Depends(get_db)):
    """Verwijder een weekplan (soft delete)"""
    weekplan = db.query(WeekPlan).filter(
        WeekPlan.id == weekplan_id,
        WeekPlan.is_active == True
    ).first()
    
    if not weekplan:
        raise HTTPException(status_code=404, detail="Weekplan niet gevonden")
    
    # Soft delete
    weekplan.is_active = False
    weekplan.updated_at = datetime.now()
    db.commit()
    
    return {"ok": True, "message": "Weekplan gearchiveerd"}

@app.get("/weekplans/{weekplan_id}/shopping-list", response_model=ShoppingListResponse)
def get_shopping_list(weekplan_id: int, db: Session = Depends(get_db)):
    """Genereer boodschappenlijst voor een weekplan"""
    weekplan = db.query(WeekPlan).filter(
        WeekPlan.id == weekplan_id,
        WeekPlan.is_active == True
    ).first()
    
    if not weekplan:
        raise HTTPException(status_code=404, detail="Weekplan niet gevonden")
    
    try:
        ingredient_counts = {}
        total_servings = 0
        
        for item in weekplan.items:
            if item.dish and item.dish.ingredients:
                total_servings += item.servings
                
                # Parse ingredients (newline separated)
                ingredients = item.dish.ingredients.split('\n')
                for ingredient in ingredients:
                    ingredient = ingredient.strip()
                    if ingredient:
                        # Clean up ingredient text
                        ingredient_lower = ingredient.lower()
                        if ingredient_lower in ingredient_counts:
                            ingredient_counts[ingredient_lower] += 1
                        else:
                            ingredient_counts[ingredient_lower] = 1
        
        # Format ingredients list
        formatted_ingredients = []
        for ingredient, count in sorted(ingredient_counts.items()):
            if count > 1:
                formatted_ingredients.append(f"{ingredient} (gebruikt in {count} gerechten)")
            else:
                formatted_ingredients.append(ingredient)
        
        return {
            "weekplan_id": weekplan_id,
            "weekplan_name": weekplan.name,
            "ingredients": formatted_ingredients,
            "total_servings": total_servings
        }
        
    except Exception as e:
        print(f"Error generating shopping list: {e}")
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")


# ===== EINDE WEEKPLAN API ENDPOINTS =====


# Ingredient endpoints
@app.get("/ingredients")
def get_ingredients(db: Session = Depends(get_db)):
    ings = db.query(Ingredient).order_by(Ingredient.name).all()
    # attach favorite flag if present
    metas = {m.ingredient_name: m for m in db.query(IngredientMeta).all()}
    result = []
    for i in ings:
        fav = metas.get(i.name)
        result.append({"name": i.name, "canonical_unit": i.canonical_unit, "favorite": bool(fav and fav.favorite)})
    return result


@app.get("/ingredients/favorites")
def get_favorite_ingredients(db: Session = Depends(get_db)):
    metas = db.query(IngredientMeta).filter(IngredientMeta.favorite == 1).all()
    return [m.ingredient_name for m in metas]


@app.post("/ingredients/favorite")
def toggle_favorite(name: str, db: Session = Depends(get_db)):
    meta = db.query(IngredientMeta).filter(IngredientMeta.ingredient_name == name).first()
    if not meta:
        meta = IngredientMeta(ingredient_name=name, favorite=1)
        db.add(meta)
    else:
        meta.favorite = 0 if meta.favorite == 1 else 1
    db.commit()
    return {"ingredient": name, "favorite": bool(meta.favorite)}


@app.post("/ingredients/import")
def import_ingredients(names: list[str], db: Session = Depends(get_db)):
    # names: list of ingredient names
    existing = {i.name for i in db.query(Ingredient).all()}
    to_add = [Ingredient(name=n) for n in names if n not in existing]
    if to_add:
        db.bulk_save_objects(to_add)
        db.commit()
    return {"added": len(to_add)}


@app.get("/ingredients/export")
def export_ingredients(db: Session = Depends(get_db)):
    ings = db.query(Ingredient).order_by(Ingredient.name).all()
    return [i.name for i in ings]


class IngredientCreate(BaseModel):
    name: str
    canonical_unit: str | None = None


@app.post("/ingredients")
def create_ingredient(ing: IngredientCreate, db: Session = Depends(get_db)):
    existing = db.query(Ingredient).filter(Ingredient.name == ing.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Ingredient bestaat al")
    db_ing = Ingredient(name=ing.name, canonical_unit=ing.canonical_unit)
    db.add(db_ing)
    db.commit()
    db.refresh(db_ing)
    return db_ing


# ===== EENVOUDIGE AUTHENTICATIE ENDPOINTS =====

class LoginRequest(BaseModel):
    email: str
    password: str

class RegisterRequest(BaseModel):
    email: str
    password: str
    voornaam: str
    achternaam: str

class UserResponse(BaseModel):
    id: int
    email: str
    voornaam: str
    achternaam: str

# Global variable to store current logged in user (for mock auth)
current_logged_user = {
    "id": 1,
    "email": "guest@example.com", 
    "voornaam": "Gast",
    "achternaam": "Gebruiker"
}

@app.post("/auth/login")
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Eenvoudige login - voor nu accepteer elke combinatie"""
    try:
        global current_logged_user
        
        # Voor nu: eenvoudige mock authenticatie
        # In productie: echte wachtwoord verificatie
        
        # Extract name from email for more personalized experience
        name_part = request.email.split('@')[0]
        if '.' in name_part:
            parts = name_part.split('.')
            voornaam = parts[0].capitalize()
            achternaam = parts[1].capitalize() if len(parts) > 1 else "Gebruiker"
        else:
            voornaam = name_part.capitalize()
            achternaam = "Gebruiker"
        
        user_data = {
            "id": 1,
            "email": request.email,
            "voornaam": voornaam,
            "achternaam": achternaam
        }
        
        # Store the logged in user globally
        current_logged_user = user_data
        
        # Mock JWT token (in productie: echte JWT)
        fake_token = f"mock_token_{request.email}"
        
        return {
            "access_token": fake_token,
            "token_type": "bearer",
            "user": user_data
        }
    except Exception as e:
        print(f"Login error: {e}")
        raise HTTPException(status_code=400, detail="Login mislukt")

@app.post("/auth/register")
def register(request: RegisterRequest, db: Session = Depends(get_db)):
    """Eenvoudige registratie - voor nu sla niets op"""
    try:
        # Voor nu: accepteer elke registratie
        # In productie: opslaan in database met wachtwoord hashing
        user_data = {
            "id": 1,
            "email": request.email,
            "voornaam": request.voornaam,
            "achternaam": request.achternaam
        }
        
        # Mock JWT token (in productie: echte JWT)
        fake_token = f"mock_token_{request.email}"
        
        return {
            "access_token": fake_token,
            "token_type": "bearer",
            "user": user_data
        }
    except Exception as e:
        print(f"Register error: {e}")
        raise HTTPException(status_code=400, detail="Registratie mislukt")

@app.get("/auth/me")
def get_current_user():
    """Geef huidige gebruiker info terug - gebruikt opgeslagen login data"""
    try:
        global current_logged_user
        return current_logged_user
    except Exception as e:
        print(f"Get user error: {e}")
        raise HTTPException(status_code=401, detail="Niet geautoriseerd")

# ===== EINDE AUTHENTICATIE ENDPOINTS =====

if __name__ == "__main__":
    import uvicorn
    import os
    
    # Use Railway's PORT environment variable in production, otherwise localhost:8002
    port = int(os.environ.get("PORT", 8002))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    
    uvicorn.run(app, host=host, port=port, log_level="debug")
