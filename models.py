from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import bcrypt


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relatie naar weekplannen
    weekplans = relationship("WeekPlan", back_populates="user", cascade="all, delete-orphan")
    
    def verify_password(self, password: str) -> bool:
        """Verifieer wachtwoord tegen hash"""
        return bcrypt.checkpw(password.encode('utf-8'), self.hashed_password.encode('utf-8'))
    
    @staticmethod
    def hash_password(password: str) -> str:
        """Hash een wachtwoord"""
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')


class Dish(Base):
    __tablename__ = "dishes"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(Text, nullable=True)
    ingredients = Column(Text, nullable=True)  # Newline-gescheiden lijst
    servings = Column(Integer, nullable=True, default=4)  # Aantal personen
    # Search/meta fields
    category = Column(String(100), nullable=True, index=True)
    prep_time = Column(Integer, nullable=True)  # minuten
    difficulty = Column(String(50), nullable=True, index=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    # Popularity metrics
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    
    # Relatie naar weekplan items
    weekplan_items = relationship("WeekPlanItem", back_populates="dish")


class Ingredient(Base):
    __tablename__ = "ingredients"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    canonical_unit = Column(String, nullable=True)  # bijv. gram, ml, stuks


class IngredientMeta(Base):
    __tablename__ = "ingredient_meta"
    
    id = Column(Integer, primary_key=True, index=True)
    ingredient_name = Column(String, unique=True, index=True, nullable=False)
    favorite = Column(Integer, default=0)  # 0/1


class WeekPlan(Base):
    __tablename__ = "weekplans"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # nullable voor gastgebruikers
    start_date = Column(DateTime, nullable=False)  # Startdatum van de week
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    is_active = Column(Boolean, default=True)  # Voor archivering
    
    # Relaties
    user = relationship("User", back_populates="weekplans")
    items = relationship("WeekPlanItem", back_populates="weekplan", cascade="all, delete-orphan")
    
    def get_dish_for_day(self, day_index: int):
        """Haal gerecht op voor specifieke dag (0=maandag, 6=zondag)"""
        for item in self.items:
            if item.day_of_week == day_index:
                return item.dish
        return None


class WeekPlanItem(Base):
    __tablename__ = "weekplan_items"
    
    id = Column(Integer, primary_key=True, index=True)
    weekplan_id = Column(Integer, ForeignKey("weekplans.id"), nullable=False)
    dish_id = Column(Integer, ForeignKey("dishes.id"), nullable=False)
    day_of_week = Column(Integer, nullable=False)  # 0=maandag, 1=dinsdag, ..., 6=zondag
    servings = Column(Integer, nullable=False, default=4)  # Aantal personen voor dit gerecht
    notes = Column(Text, nullable=True)  # Optionele notities
    created_at = Column(DateTime, default=func.now())
    
    # Relaties
    weekplan = relationship("WeekPlan", back_populates="items")
    dish = relationship("Dish", back_populates="weekplan_items")


# Legacy WeekMenu model (behouden voor backward compatibility)
class WeekMenu(Base):
    __tablename__ = "weekmenus"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    # Relatie naar 7 gerechten (1 per dag)
    monday_id = Column(Integer, ForeignKey("dishes.id"))
    tuesday_id = Column(Integer, ForeignKey("dishes.id"))
    wednesday_id = Column(Integer, ForeignKey("dishes.id"))
    thursday_id = Column(Integer, ForeignKey("dishes.id"))
    friday_id = Column(Integer, ForeignKey("dishes.id"))
    saturday_id = Column(Integer, ForeignKey("dishes.id"))
    sunday_id = Column(Integer, ForeignKey("dishes.id"))

    monday = relationship("Dish", foreign_keys=[monday_id])
    tuesday = relationship("Dish", foreign_keys=[tuesday_id])
    wednesday = relationship("Dish", foreign_keys=[wednesday_id])
    thursday = relationship("Dish", foreign_keys=[thursday_id])
    friday = relationship("Dish", foreign_keys=[friday_id])
    saturday = relationship("Dish", foreign_keys=[saturday_id])
    sunday = relationship("Dish", foreign_keys=[sunday_id])


# New Recipe model to store raw submitted recipes and their classification
class Recipe(Base):
    __tablename__ = "recipes"

    id = Column(Integer, primary_key=True, index=True)
    original_text = Column(Text, nullable=False)
    classification = Column(String(100), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=func.now())
    # popularity
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)

    # Optional relation to user
    user = relationship("User", backref="recipes")


class CategoryKeyword(Base):
    __tablename__ = 'category_keywords'
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(100), index=True, nullable=False)
    keyword = Column(String(200), nullable=False, index=True)
    weight = Column(Integer, default=1)
    # New fields for moderation/promotion
    approved = Column(Boolean, default=False, index=True)
    votes = Column(Integer, default=0)


class Feedback(Base):
    __tablename__ = 'feedback'
    id = Column(Integer, primary_key=True, index=True)
    recipe_id = Column(Integer, ForeignKey('recipes.id'), nullable=False)
    old_classification = Column(String(100), nullable=True)
    new_classification = Column(String(100), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    created_at = Column(DateTime, default=func.now())

    recipe = relationship('Recipe', backref='feedbacks')
