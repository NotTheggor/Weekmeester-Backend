"""
Enhanced database configuration voor PostgreSQL
WeekPlanner Backend met alle nieuwe functionaliteiten
"""

import os
from sqlalchemy import create_engine, MetaData
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import logging
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Database configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://weekmenu_user:weekmenu_password@localhost:5432/weekmenu"
)

# For development, fallback to SQLite if PostgreSQL is not available
FALLBACK_TO_SQLITE = os.getenv("FALLBACK_TO_SQLITE", "true").lower() == "true"
SQLITE_DATABASE_URL = "sqlite:///./weekmenu.db"

# Logging configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self):
        self.engine = None
        self.SessionLocal = None
        self.Base = declarative_base()
        self.metadata = MetaData()
        self.is_postgresql = False
        
    def initialize_database(self):
        """Initialize database connection with fallback logic"""
        try:
            # Try PostgreSQL first
            self.engine = create_engine(
                DATABASE_URL,
                pool_pre_ping=True,
                pool_recycle=3600,
                echo=os.getenv("SQL_DEBUG", "false").lower() == "true"
            )
            
            # Test connection
            with self.engine.connect() as conn:
                conn.execute("SELECT 1")
            
            self.is_postgresql = True
            logger.info(f"🗄️ Connected to PostgreSQL: {DATABASE_URL.split('@')[1] if '@' in DATABASE_URL else 'localhost'}")
            
        except Exception as e:
            if FALLBACK_TO_SQLITE:
                logger.warning(f"PostgreSQL connection failed: {e}")
                logger.info("🗄️ Falling back to SQLite...")
                
                self.engine = create_engine(
                    SQLITE_DATABASE_URL,
                    connect_args={"check_same_thread": False},
                    poolclass=StaticPool,
                    echo=os.getenv("SQL_DEBUG", "false").lower() == "true"
                )
                self.is_postgresql = False
                logger.info(f"🗄️ Using SQLite: {SQLITE_DATABASE_URL}")
            else:
                logger.error(f"Database connection failed: {e}")
                raise
        
        # Create session factory
        self.SessionLocal = sessionmaker(
            autocommit=False, 
            autoflush=False, 
            bind=self.engine
        )
        
        # Set metadata
        self.metadata.bind = self.engine
        
    def get_session(self):
        """Get database session"""
        db = self.SessionLocal()
        try:
            yield db
        finally:
            db.close()
    
    def create_tables(self):
        """Create all tables"""
        if self.engine is None:
            raise RuntimeError("Database not initialized")
        
        # Import models to register them
        from .models_postgresql import *
        
        self.Base.metadata.create_all(bind=self.engine)
        logger.info("✅ Database tables created/verified")
    
    def get_database_info(self):
        """Get database information"""
        return {
            "type": "PostgreSQL" if self.is_postgresql else "SQLite",
            "url": DATABASE_URL if self.is_postgresql else SQLITE_DATABASE_URL,
            "engine": str(self.engine.url) if self.engine else None
        }

# Global database manager instance
db_manager = DatabaseManager()

# Initialize database on import
try:
    db_manager.initialize_database()
except Exception as e:
    logger.error(f"Failed to initialize database: {e}")
    raise

# Convenience exports
engine = db_manager.engine
SessionLocal = db_manager.SessionLocal
Base = db_manager.Base
get_db = db_manager.get_session

# Database dependency for FastAPI
def get_database_session():
    """FastAPI dependency for database sessions"""
    return next(get_db())

# Health check function
async def check_database_health():
    """Check if database is healthy"""
    try:
        db = next(get_db())
        if db_manager.is_postgresql:
            db.execute("SELECT 1")
        else:
            db.execute("SELECT 1")
        return {"status": "healthy", "type": "PostgreSQL" if db_manager.is_postgresql else "SQLite"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}
    finally:
        db.close()

# Utility functions
def execute_raw_sql(query, params=None):
    """Execute raw SQL query"""
    db = next(get_db())
    try:
        result = db.execute(query, params or {})
        db.commit()
        return result
    except Exception as e:
        db.rollback()
        logger.error(f"SQL execution failed: {e}")
        raise
    finally:
        db.close()

def get_table_info():
    """Get information about all tables"""
    db = next(get_db())
    try:
        if db_manager.is_postgresql:
            result = db.execute("""
                SELECT table_name, column_name, data_type 
                FROM information_schema.columns 
                WHERE table_schema = 'public'
                ORDER BY table_name, ordinal_position
            """)
        else:
            result = db.execute("""
                SELECT name as table_name FROM sqlite_master 
                WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            """)
        
        return result.fetchall()
    finally:
        db.close()

# Environment info
def get_environment_info():
    """Get environment information"""
    return {
        "database_type": "PostgreSQL" if db_manager.is_postgresql else "SQLite",
        "database_url": DATABASE_URL if db_manager.is_postgresql else SQLITE_DATABASE_URL,
        "fallback_enabled": FALLBACK_TO_SQLITE,
        "sql_debug": os.getenv("SQL_DEBUG", "false").lower() == "true",
        "environment": os.getenv("ENVIRONMENT", "development")
    }

if __name__ == "__main__":
    # Test database connection
    print("Testing database connection...")
    info = db_manager.get_database_info()
    print(f"Database type: {info['type']}")
    print(f"Database URL: {info['url']}")
    
    # Test query
    try:
        db = next(get_db())
        result = db.execute("SELECT 1 as test").fetchone()
        print(f"Test query result: {result}")
        print("✅ Database connection successful!")
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
    finally:
        db.close()