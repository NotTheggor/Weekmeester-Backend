"""
Enhanced SQLAlchemy models voor PostgreSQL
WeekPlanner met alle nieuwe functionaliteiten
"""

from sqlalchemy import (
    Boolean, Column, Integer, String, Text, DateTime, Numeric, 
    ForeignKey, UniqueConstraint, CheckConstraint, Index
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship, backref
from sqlalchemy.sql import func
from database_postgresql import Base
import uuid
from datetime import datetime
from enum import Enum

class SeasonEnum(str, Enum):
    SPRING = "spring"
    SUMMER = "summer"
    AUTUMN = "autumn"
    WINTER = "winter"
    ALL = "all"

class MealTypeEnum(str, Enum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"
    DESSERT = "dessert"

class FeedbackValueEnum(int, Enum):
    DISLIKE = -1
    LIKE = 1

class Gebruiker(Base):
    """Gebruikers model voor authenticatie en personalisatie"""
    __tablename__ = "gebruikers"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    wachtwoord_hash = Column(String(255), nullable=False)
    voornaam = Column(String(100))
    achternaam = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_login = Column(DateTime(timezone=True))
    is_active = Column(Boolean, default=True)
    privacy_settings = Column(JSONB, default={
        "data_collection": True,
        "personalized_suggestions": True,
        "community_learning": True
    })
    
    # Relationships
    recepten = relationship("Recept", back_populates="creator", cascade="all, delete-orphan")
    favorieten = relationship("Favoriet", back_populates="gebruiker", cascade="all, delete-orphan")
    feedback = relationship("Feedback", back_populates="gebruiker", cascade="all, delete-orphan")
    categorien = relationship("Categorie", back_populates="creator", cascade="all, delete-orphan")
    user_learning_data = relationship("UserLearningData", back_populates="gebruiker", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Gebruiker(id={self.id}, email='{self.email}')>"
    
    @property
    def full_name(self):
        if self.voornaam and self.achternaam:
            return f"{self.voornaam} {self.achternaam}"
        return self.voornaam or self.achternaam or self.email

class Recept(Base):
    """Recepten model met uitgebreide functionaliteit"""
    __tablename__ = "recepten"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False, index=True)
    ingredients = Column(Text)  # Legacy field for migration
    instructions = Column(Text)
    created_by = Column(Integer, ForeignKey("gebruikers.id", ondelete="SET NULL"))
    is_public = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    difficulty_level = Column(Integer, CheckConstraint('difficulty_level >= 1 AND difficulty_level <= 5'))
    prep_time = Column(Integer)  # in minutes
    cook_time = Column(Integer)  # in minutes
    servings = Column(Integer, default=4)
    calories_per_serving = Column(Integer)
    cuisine_type = Column(String(100))
    season = Column(String(20), default=SeasonEnum.ALL)
    meal_type = Column(String(50), default=MealTypeEnum.DINNER)
    is_approved = Column(Boolean, default=False, index=True)
    original_source = Column(String(500))
    popularity_score = Column(Numeric(3, 2), default=0.0, index=True)
    
    # Relationships
    creator = relationship("Gebruiker", back_populates="recepten")
    recept_ingredienten = relationship("ReceptIngredient", back_populates="recept", cascade="all, delete-orphan")
    afbeeldingen = relationship("Afbeelding", back_populates="recept", cascade="all, delete-orphan")
    favorieten = relationship("Favoriet", back_populates="recept", cascade="all, delete-orphan")
    feedback = relationship("Feedback", back_populates="recept", cascade="all, delete-orphan")
    recept_categorien = relationship("ReceptCategorie", back_populates="recept", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index('idx_recept_search', 'title', 'cuisine_type'),
        Index('idx_recept_meal_season', 'meal_type', 'season'),
        Index('idx_recept_public_approved', 'is_public', 'is_approved'),
    )
    
    def __repr__(self):
        return f"<Recept(id={self.id}, title='{self.title}')>"
    
    @property
    def total_time(self):
        """Totale bereidingstijd"""
        prep = self.prep_time or 0
        cook = self.cook_time or 0
        return prep + cook
    
    @property
    def difficulty_text(self):
        """Difficulty level als tekst"""
        levels = {1: "Zeer makkelijk", 2: "Makkelijk", 3: "Gemiddeld", 4: "Moeilijk", 5: "Zeer moeilijk"}
        return levels.get(self.difficulty_level, "Onbekend")

class Ingredient(Base):
    """Genormaliseerde ingrediënten tabel"""
    __tablename__ = "ingredienten"
    
    id = Column(Integer, primary_key=True, index=True)
    naam = Column(String(200), unique=True, nullable=False, index=True)
    category = Column(String(100), index=True)
    unit = Column(String(50))
    calories_per_100g = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    recept_ingredienten = relationship("ReceptIngredient", back_populates="ingredient")
    
    def __repr__(self):
        return f"<Ingredient(id={self.id}, naam='{self.naam}')>"

class ReceptIngredient(Base):
    """Junction table voor recept-ingrediënt relaties"""
    __tablename__ = "recept_ingredienten"
    
    id = Column(Integer, primary_key=True, index=True)
    recept_id = Column(Integer, ForeignKey("recepten.id", ondelete="CASCADE"), nullable=False)
    ingredient_id = Column(Integer, ForeignKey("ingredienten.id", ondelete="CASCADE"), nullable=False)
    hoeveelheid = Column(Numeric(10, 2))
    eenheid = Column(String(50))
    is_optional = Column(Boolean, default=False)
    
    # Relationships
    recept = relationship("Recept", back_populates="recept_ingredienten")
    ingredient = relationship("Ingredient", back_populates="recept_ingredienten")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('recept_id', 'ingredient_id', name='unique_recept_ingredient'),
        Index('idx_recept_ingredient_recept', 'recept_id'),
        Index('idx_recept_ingredient_ingredient', 'ingredient_id'),
    )
    
    def __repr__(self):
        return f"<ReceptIngredient(recept_id={self.recept_id}, ingredient_id={self.ingredient_id})>"

class Afbeelding(Base):
    """Afbeeldingen voor recepten"""
    __tablename__ = "afbeeldingen"
    
    id = Column(Integer, primary_key=True, index=True)
    recept_id = Column(Integer, ForeignKey("recepten.id", ondelete="CASCADE"), nullable=False)
    url = Column(String(1000), nullable=False)
    bron = Column(String(200))
    alt_text = Column(String(500))
    is_primary = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    is_broken = Column(Boolean, default=False)
    
    # Relationships
    recept = relationship("Recept", back_populates="afbeeldingen")
    
    def __repr__(self):
        return f"<Afbeelding(id={self.id}, recept_id={self.recept_id})>"

class Categorie(Base):
    """Gebruiker-gedefinieerde categorieën"""
    __tablename__ = "categorien"
    
    id = Column(Integer, primary_key=True, index=True)
    naam = Column(String(200), nullable=False)
    beschrijving = Column(Text)
    created_by = Column(Integer, ForeignKey("gebruikers.id", ondelete="CASCADE"))
    is_system_category = Column(Boolean, default=False, index=True)
    color = Column(String(7))  # hex color
    icon = Column(String(50))  # emoji or icon name
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    creator = relationship("Gebruiker", back_populates="categorien")
    recept_categorien = relationship("ReceptCategorie", back_populates="categorie", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('naam', 'created_by', name='unique_category_per_user'),
        Index('idx_category_system', 'is_system_category'),
    )
    
    def __repr__(self):
        return f"<Categorie(id={self.id}, naam='{self.naam}')>"

class ReceptCategorie(Base):
    """Junction table voor recept-categorie relaties"""
    __tablename__ = "recept_categorien"
    
    id = Column(Integer, primary_key=True, index=True)
    recept_id = Column(Integer, ForeignKey("recepten.id", ondelete="CASCADE"), nullable=False)
    categorie_id = Column(Integer, ForeignKey("categorien.id", ondelete="CASCADE"), nullable=False)
    added_by = Column(Integer, ForeignKey("gebruikers.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    recept = relationship("Recept", back_populates="recept_categorien")
    categorie = relationship("Categorie", back_populates="recept_categorien")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('recept_id', 'categorie_id', name='unique_recept_category'),
    )
    
    def __repr__(self):
        return f"<ReceptCategorie(recept_id={self.recept_id}, categorie_id={self.categorie_id})>"

class Favoriet(Base):
    """Favorieten van gebruikers"""
    __tablename__ = "favorieten"
    
    id = Column(Integer, primary_key=True, index=True)
    gebruiker_id = Column(Integer, ForeignKey("gebruikers.id", ondelete="CASCADE"), nullable=False)
    recept_id = Column(Integer, ForeignKey("recepten.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    notities = Column(Text)
    rating = Column(Integer, CheckConstraint('rating >= 1 AND rating <= 5'))
    
    # Relationships
    gebruiker = relationship("Gebruiker", back_populates="favorieten")
    recept = relationship("Recept", back_populates="favorieten")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('gebruiker_id', 'recept_id', name='unique_user_favorite'),
        Index('idx_favoriet_gebruiker', 'gebruiker_id'),
        Index('idx_favoriet_created', 'created_at'),
    )
    
    def __repr__(self):
        return f"<Favoriet(gebruiker_id={self.gebruiker_id}, recept_id={self.recept_id})>"

class Feedback(Base):
    """Feedback op suggesties voor AI learning"""
    __tablename__ = "feedback"
    
    id = Column(Integer, primary_key=True, index=True)
    gebruiker_id = Column(Integer, ForeignKey("gebruikers.id", ondelete="CASCADE"), nullable=False)
    recept_id = Column(Integer, ForeignKey("recepten.id", ondelete="CASCADE"), nullable=False)
    suggestie_type = Column(String(100), nullable=False, index=True)
    waarde = Column(Integer, CheckConstraint('waarde IN (-1, 1)'), nullable=False)
    context = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    session_id = Column(String(100))
    
    # Relationships
    gebruiker = relationship("Gebruiker", back_populates="feedback")
    recept = relationship("Recept", back_populates="feedback")
    
    # Indexes
    __table_args__ = (
        Index('idx_feedback_user_type', 'gebruiker_id', 'suggestie_type'),
        Index('idx_feedback_recept_value', 'recept_id', 'waarde'),
        Index('idx_feedback_session', 'session_id'),
        Index('idx_feedback_created', 'created_at'),
    )
    
    def __repr__(self):
        return f"<Feedback(id={self.id}, gebruiker_id={self.gebruiker_id}, waarde={self.waarde})>"

class UserLearningData(Base):
    """Individuele gebruiker learning data"""
    __tablename__ = "user_learning_data"
    
    id = Column(Integer, primary_key=True, index=True)
    gebruiker_id = Column(Integer, ForeignKey("gebruikers.id", ondelete="CASCADE"), nullable=False)
    data_type = Column(String(100), nullable=False, index=True)
    data_key = Column(String(200), nullable=False)
    data_value = Column(JSONB, nullable=False)
    confidence_score = Column(Numeric(3, 2), default=1.0)
    last_updated = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    gebruiker = relationship("Gebruiker", back_populates="user_learning_data")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('gebruiker_id', 'data_type', 'data_key', name='unique_user_learning_entry'),
        Index('idx_user_learning_type_key', 'data_type', 'data_key'),
        Index('idx_user_learning_updated', 'last_updated'),
    )
    
    def __repr__(self):
        return f"<UserLearningData(gebruiker_id={self.gebruiker_id}, type='{self.data_type}')>"

class GlobalLearningData(Base):
    """Collectieve learning data van alle gebruikers"""
    __tablename__ = "global_learning_data"
    
    id = Column(Integer, primary_key=True, index=True)
    data_type = Column(String(100), nullable=False, index=True)
    data_key = Column(String(200), nullable=False)
    data_value = Column(JSONB, nullable=False)
    sample_size = Column(Integer, default=1)
    confidence_score = Column(Numeric(3, 2), default=1.0)
    last_updated = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('data_type', 'data_key', name='unique_global_learning_entry'),
        Index('idx_global_learning_type_key', 'data_type', 'data_key'),
        Index('idx_global_learning_confidence', 'confidence_score'),
    )
    
    def __repr__(self):
        return f"<GlobalLearningData(type='{self.data_type}', sample_size={self.sample_size})>"

# Helper functions
def get_system_categories():
    """Get all system-defined categories"""
    from database_postgresql import SessionLocal
    db = SessionLocal()
    try:
        return db.query(Categorie).filter(Categorie.is_system_category == True).all()
    finally:
        db.close()

def get_popular_recipes(limit=10):
    """Get most popular recipes based on feedback and favorites"""
    from database_postgresql import SessionLocal
    db = SessionLocal()
    try:
        return db.query(Recept).filter(
            Recept.is_public == True,
            Recept.is_approved == True
        ).order_by(Recept.popularity_score.desc()).limit(limit).all()
    finally:
        db.close()

def update_recipe_popularity(recept_id):
    """Update recipe popularity based on feedback and favorites"""
    from database_postgresql import SessionLocal
    from sqlalchemy import func
    
    db = SessionLocal()
    try:
        # Calculate popularity score based on feedback and favorites
        feedback_score = db.query(func.avg(Feedback.waarde)).filter(
            Feedback.recept_id == recept_id
        ).scalar() or 0
        
        favorite_count = db.query(func.count(Favoriet.id)).filter(
            Favoriet.recept_id == recept_id
        ).scalar() or 0
        
        # Weighted popularity score
        popularity = (feedback_score * 0.7) + (min(favorite_count / 10, 1) * 0.3)
        
        # Update recipe
        db.query(Recept).filter(Recept.id == recept_id).update({
            "popularity_score": round(popularity, 2)
        })
        db.commit()
        
        return popularity
    finally:
        db.close()

if __name__ == "__main__":
    # Test models
    print("Testing PostgreSQL models...")
    from database_postgresql import engine, SessionLocal
    
    # Create tables
    Base.metadata.create_all(bind=engine)
    print("✅ All tables created successfully!")
    
    # Test basic operations
    db = SessionLocal()
    try:
        # Count existing records
        user_count = db.query(Gebruiker).count()
        recipe_count = db.query(Recept).count()
        ingredient_count = db.query(Ingredient).count()
        
        print(f"📊 Current data:")
        print(f"  - Users: {user_count}")
        print(f"  - Recipes: {recipe_count}")
        print(f"  - Ingredients: {ingredient_count}")
        
    finally:
        db.close()
    
    print("🎉 Models test completed!")