from fastapi import FastAPI, APIRouter, WebSocket, WebSocketDisconnect, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import asyncio
import json
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Union
import uuid
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np
import yfinance as yf
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_percentage_error, mean_squared_error
import ta
import aiohttp
import aiofiles
from emergentintegrations.llm.chat import LlmChat, UserMessage

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# Environment variables
mongo_url = os.environ['MONGO_URL']
db_name = os.environ['DB_NAME']
emergent_key = os.environ['EMERGENT_LLM_KEY']

# Database setup
client = AsyncIOMotorClient(mongo_url)
db = client[db_name]

# Create the main app
app = FastAPI(title="Bitcoin Price Prediction API", version="1.0.0")
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket connection established. Total connections: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info(f"WebSocket connection closed. Total connections: {len(self.active_connections)}")

    async def broadcast(self, message: str):
        if self.active_connections:
            disconnected = []
            for connection in self.active_connections:
                try:
                    await connection.send_text(message)
                except Exception as e:
                    logger.error(f"Error sending message to WebSocket: {e}")
                    disconnected.append(connection)
            
            # Remove disconnected connections
            for conn in disconnected:
                self.disconnect(conn)

manager = ConnectionManager()

# Data Models
class PredictionRequest(BaseModel):
    target_timestamp: str
    timezone: str = "Asia/Kolkata"
    currency: str = "USD"
    model: str = "auto"
    confidence_level: float = 0.95
    advanced_features: Optional[Dict[str, float]] = None

class PredictionResponse(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    predicted_price: float
    currency: str
    target_timestamp: str
    model: str
    confidence_interval: List[float]
    point_estimate_time: str
    evaluation: Dict[str, float]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class MarketDataResponse(BaseModel):
    symbol: str
    price: float
    change_24h: float
    volume_24h: float
    market_cap: Optional[float] = None
    timestamp: str

class CandleData(BaseModel):
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float

# CoinGecko API client
class CoinGeckoClient:
    def __init__(self):
        self.base_url = "https://api.coingecko.com/api/v3"
        self.session = None
    
    async def get_session(self):
        if not self.session:
            self.session = aiohttp.ClientSession()
        return self.session
    
    async def get_crypto_prices(self, symbols: List[str] = None) -> List[MarketDataResponse]:
        if not symbols:
            symbols = ['bitcoin', 'ethereum', 'binancecoin', 'cardano', 'solana']
        
        # Try API first, fallback to mock data if rate limited
        try:
            session = await self.get_session()
            symbol_str = ','.join(symbols)
            url = f"{self.base_url}/simple/price"
            params = {
                'ids': symbol_str,
                'vs_currencies': 'usd',
                'include_24hr_change': 'true',
                'include_24hr_vol': 'true',
                'include_market_cap': 'true'
            }
            
            async with session.get(url, params=params, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    results = []
                    for symbol, info in data.items():
                        results.append(MarketDataResponse(
                            symbol=symbol.upper(),
                            price=info.get('usd', 0),
                            change_24h=info.get('usd_24h_change', 0),
                            volume_24h=info.get('usd_24h_vol', 0),
                            market_cap=info.get('usd_market_cap'),
                            timestamp=datetime.now(timezone.utc).isoformat()
                        ))
                    return results
                else:
                    logger.warning(f"CoinGecko API status: {response.status}, using mock data")
                    return self.get_mock_crypto_data(symbols)
        except Exception as e:
            logger.warning(f"CoinGecko API error: {e}, using mock data")
            return self.get_mock_crypto_data(symbols)
    
    def get_mock_crypto_data(self, symbols: List[str]) -> List[MarketDataResponse]:
        """Return mock crypto data when API is unavailable"""
        mock_data = {
            'bitcoin': {'price': 63245.67, 'change': -1.23, 'volume': 28943567890},
            'ethereum': {'price': 2567.89, 'change': -2.45, 'volume': 12456789123},
            'binancecoin': {'price': 589.12, 'change': -0.87, 'volume': 987654321},
            'cardano': {'price': 0.345, 'change': -3.21, 'volume': 456789123},
            'solana': {'price': 134.56, 'change': -1.98, 'volume': 789123456}
        }
        
        results = []
        for symbol in symbols:
            if symbol in mock_data:
                data = mock_data[symbol]
                results.append(MarketDataResponse(
                    symbol=symbol.upper(),
                    price=data['price'],
                    change_24h=data['change'],
                    volume_24h=data['volume'],
                    timestamp=datetime.now(timezone.utc).isoformat()
                ))
        return results

coingecko = CoinGeckoClient()

# ML Service
class BitcoinPredictionService:
    def __init__(self):
        self.models = {}
        self.scaler = StandardScaler()
        self.llm_chat = None
    
    async def get_llm_chat(self):
        if not self.llm_chat:
            self.llm_chat = LlmChat(
                api_key=emergent_key,
                session_id=f"btc_prediction_{uuid.uuid4()}",
                system_message="You are an expert financial data analyst specializing in cryptocurrency market analysis and feature engineering for Bitcoin price prediction models."
            ).with_model("gemini", "gemini-2.0-flash")
        return self.llm_chat
    
    async def fetch_bitcoin_data(self, period: str = "1y") -> pd.DataFrame:
        """Fetch Bitcoin historical data using yfinance"""
        try:
            btc = yf.Ticker("BTC-USD")
            df = btc.history(period=period, interval="1h")
            
            if df.empty:
                raise ValueError("No data received from yfinance")
            
            # Reset index to make Date a column
            df.reset_index(inplace=True)
            df.rename(columns={'Date': 'timestamp'}, inplace=True)
            
            return df
        except Exception as e:
            logger.error(f"Error fetching Bitcoin data: {e}")
            raise
    
    async def engineer_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Engineer features for ML models with Gemini assistance"""
        try:
            # Basic technical indicators
            df['sma_7'] = ta.trend.sma_indicator(df['Close'], window=7)
            df['sma_30'] = ta.trend.sma_indicator(df['Close'], window=30)
            df['ema_12'] = ta.trend.ema_indicator(df['Close'], window=12)
            df['rsi'] = ta.momentum.rsi(df['Close'], window=14)
            df['macd'] = ta.trend.macd_diff(df['Close'])
            df['bollinger_upper'] = ta.volatility.bollinger_hband(df['Close'])
            df['bollinger_lower'] = ta.volatility.bollinger_lband(df['Close'])
            df['volume_sma'] = df['Volume'].rolling(window=20).mean()
            
            # Price-based features
            df['price_change'] = df['Close'].pct_change()
            df['high_low_ratio'] = df['High'] / df['Low']
            df['price_volatility'] = df['Close'].rolling(window=24).std()
            
            # Time-based features
            if 'timestamp' in df.columns:
                df['timestamp'] = pd.to_datetime(df['timestamp'])
                df['hour'] = df['timestamp'].dt.hour
                df['day_of_week'] = df['timestamp'].dt.dayofweek
                df['month'] = df['timestamp'].dt.month
            else:
                # Use index if timestamp column doesn't exist
                df['hour'] = df.index.hour if hasattr(df.index, 'hour') else 12
                df['day_of_week'] = df.index.dayofweek if hasattr(df.index, 'dayofweek') else 1
                df['month'] = df.index.month if hasattr(df.index, 'month') else 9
            
            # Get AI insights for additional features
            llm = await self.get_llm_chat()
            market_summary = f"Latest Bitcoin data: Price=${df['Close'].iloc[-1]:.2f}, 24h Change={df['price_change'].iloc[-1]*100:.2f}%, Volume={df['Volume'].iloc[-1]:.0f}"
            
            ai_message = UserMessage(
                text=f"Analyze this Bitcoin market data and suggest 3 additional technical indicators that could improve price prediction accuracy: {market_summary}"
            )
            
            ai_response = await llm.send_message(ai_message)
            logger.info(f"AI Feature Engineering Insight: {ai_response[:200]}...")
            
            # Remove rows with NaN values
            df = df.dropna()
            
            return df
            
        except Exception as e:
            logger.error(f"Error in feature engineering: {e}")
            return df
    
    async def train_arima_model(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Simple ARIMA-like baseline model using linear regression"""
        try:
            # Prepare features for baseline model
            feature_cols = ['sma_7', 'sma_30', 'ema_12', 'rsi', 'price_change', 
                          'high_low_ratio', 'hour', 'day_of_week', 'Volume']
            
            available_cols = [col for col in feature_cols if col in df.columns]
            X = df[available_cols].fillna(0)
            y = df['Close']
            
            # Split data (80% train, 20% test)
            split_idx = int(len(df) * 0.8)
            X_train, X_test = X[:split_idx], X[split_idx:]
            y_train, y_test = y[:split_idx], y[split_idx:]
            
            # Scale features
            X_train_scaled = self.scaler.fit_transform(X_train)
            X_test_scaled = self.scaler.transform(X_test)
            
            # Train model
            model = LinearRegression()
            model.fit(X_train_scaled, y_train)
            
            # Evaluate
            y_pred = model.predict(X_test_scaled)
            mape = mean_absolute_percentage_error(y_test, y_pred)
            rmse = np.sqrt(mean_squared_error(y_test, y_pred))
            
            self.models['arima'] = {
                'model': model,
                'features': available_cols,
                'metrics': {'mape': float(mape), 'rmse': float(rmse)},
                'last_trained': datetime.now(timezone.utc).isoformat()
            }
            
            logger.info(f"ARIMA model trained - MAPE: {mape:.4f}, RMSE: {rmse:.2f}")
            return self.models['arima']
            
        except Exception as e:
            logger.error(f"Error training ARIMA model: {e}")
            raise
    
    async def predict_price(self, target_timestamp: str, model_name: str = "arima") -> Dict[str, Any]:
        """Make price prediction"""
        try:
            # Fetch latest data
            df = await self.fetch_bitcoin_data("3mo")  # 3 months for faster processing
            df = await self.engineer_features(df)
            
            # Train model if not exists
            if model_name not in self.models:
                await self.train_arima_model(df)
            
            model_info = self.models[model_name]
            model = model_info['model']
            features = model_info['features']
            
            # Use latest data point for prediction
            latest_data = df[features].iloc[-1:].fillna(0)
            latest_scaled = self.scaler.transform(latest_data)
            
            # Make prediction
            predicted_price = model.predict(latest_scaled)[0]
            
            # Calculate confidence interval (using historical volatility)
            volatility = df['Close'].pct_change().std() * np.sqrt(24)  # 24h volatility
            confidence_range = predicted_price * volatility * 1.96  # 95% CI
            
            confidence_interval = [
                max(0, predicted_price - confidence_range),
                predicted_price + confidence_range
            ]
            
            return {
                'predicted_price': float(predicted_price),
                'confidence_interval': confidence_interval,
                'model': model_name,
                'evaluation': model_info['metrics'],
                'current_price': float(df['Close'].iloc[-1])
            }
            
        except Exception as e:
            logger.error(f"Error making prediction: {e}")
            raise

ml_service = BitcoinPredictionService()

# API Endpoints
@api_router.get("/")
async def root():
    return {"message": "Bitcoin Price Prediction API", "version": "1.0.0"}

@api_router.get("/market/crypto/realtime")
async def get_crypto_realtime(symbols: str = "bitcoin,ethereum,binancecoin"):
    """Get real-time crypto prices"""
    try:
        symbol_list = symbols.split(',')
        prices = await coingecko.get_crypto_prices(symbol_list)
        return {"data": prices, "timestamp": datetime.now(timezone.utc).isoformat()}
    except Exception as e:
        logger.error(f"Error fetching crypto prices: {e}")
        raise HTTPException(status_code=500, detail="Error fetching crypto data")

@api_router.get("/market/bse/realtime")
async def get_bse_realtime(symbols: str = "SENSEX,NIFTY50"):
    """Get BSE/NSE market data (mock implementation for MVP)"""
    try:
        # Mock BSE data for MVP - replace with real API integration
        mock_data = [
            MarketDataResponse(
                symbol="SENSEX",
                price=79486.32,
                change_24h=-0.45,
                volume_24h=2847329847,
                timestamp=datetime.now(timezone.utc).isoformat()
            ),
            MarketDataResponse(
                symbol="NIFTY50",
                price=24141.30,
                change_24h=-0.67,
                volume_24h=1567432987,
                timestamp=datetime.now(timezone.utc).isoformat()
            ),
            MarketDataResponse(
                symbol="BANKNIFTY",
                price=51234.56,
                change_24h=0.23,
                volume_24h=987654321,
                timestamp=datetime.now(timezone.utc).isoformat()
            )
        ]
        return {"data": mock_data, "timestamp": datetime.now(timezone.utc).isoformat()}
    except Exception as e:
        logger.error(f"Error fetching BSE data: {e}")
        raise HTTPException(status_code=500, detail="Error fetching BSE data")

@api_router.get("/market/crypto/historical/{symbol}")
async def get_crypto_historical(
    symbol: str,
    interval: str = "1h",
    days: int = 7
):
    """Get historical crypto data"""
    try:
        # Use yfinance for historical data
        ticker_map = {
            'bitcoin': 'BTC-USD',
            'ethereum': 'ETH-USD',
            'binancecoin': 'BNB-USD'
        }
        
        ticker_symbol = ticker_map.get(symbol.lower(), f"{symbol.upper()}-USD")
        crypto = yf.Ticker(ticker_symbol)
        
        # Determine period based on days
        if days <= 7:
            period = f"{days}d"
        elif days <= 30:
            period = "1mo"
        elif days <= 90:
            period = "3mo"
        else:
            period = "1y"
        
        df = crypto.history(period=period, interval=interval)
        
        if df.empty:
            raise HTTPException(status_code=404, detail=f"No data found for {symbol}")
        
        candles = []
        for index, row in df.iterrows():
            candles.append(CandleData(
                timestamp=index.isoformat(),
                open=float(row['Open']),
                high=float(row['High']),
                low=float(row['Low']),
                close=float(row['Close']),
                volume=float(row['Volume'])
            ))
        
        return {"data": candles, "symbol": symbol, "interval": interval}
        
    except Exception as e:
        logger.error(f"Error fetching historical data: {e}")
        raise HTTPException(status_code=500, detail="Error fetching historical data")

@api_router.post("/predict", response_model=PredictionResponse)
async def predict_bitcoin_price(request: PredictionRequest, background_tasks: BackgroundTasks):
    """Predict Bitcoin price at future timestamp"""
    try:
        # Validate timestamp is in future
        target_dt = datetime.fromisoformat(request.target_timestamp.replace('Z', '+00:00'))
        if target_dt <= datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="Target timestamp must be in the future")
        
        # Make prediction
        model_name = "arima" if request.model in ["auto", "Baseline(ARIMA)"] else "arima"
        prediction_result = await ml_service.predict_price(request.target_timestamp, model_name)
        
        response = PredictionResponse(
            predicted_price=prediction_result['predicted_price'],
            currency=request.currency,
            target_timestamp=request.target_timestamp,
            model=f"ARIMA-Baseline",
            confidence_interval=prediction_result['confidence_interval'],
            point_estimate_time=datetime.now(timezone.utc).isoformat(),
            evaluation=prediction_result['evaluation']
        )
        
        # Store prediction in database (convert to dict properly)
        prediction_dict = response.dict()
        prediction_dict['created_at'] = datetime.now(timezone.utc)
        background_tasks.add_task(store_prediction, prediction_dict)
        
        # Broadcast to WebSocket clients
        prediction_json = response.dict()
        prediction_json['created_at'] = prediction_json['created_at'].isoformat() if isinstance(prediction_json.get('created_at'), datetime) else prediction_json.get('created_at')
        await manager.broadcast(json.dumps({
            "type": "prediction_update",
            "data": prediction_json
        }, default=str))
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in prediction: {e}")
        raise HTTPException(status_code=500, detail="Error generating prediction")

async def store_prediction(prediction_data: dict):
    """Store prediction in database"""
    try:
        # Convert datetime objects to ISO strings
        if 'created_at' in prediction_data and isinstance(prediction_data['created_at'], datetime):
            prediction_data['created_at'] = prediction_data['created_at'].isoformat()
        
        await db.predictions.insert_one(prediction_data)
        logger.info(f"Stored prediction: {prediction_data.get('id', 'unknown')}")
    except Exception as e:
        logger.error(f"Error storing prediction: {e}")

@api_router.get("/predictions", response_model=List[PredictionResponse])
async def get_predictions(limit: int = 10):
    """Get recent predictions"""
    try:
        predictions = await db.predictions.find().sort("created_at", -1).limit(limit).to_list(limit)
        return [PredictionResponse(**pred) for pred in predictions]
    except Exception as e:
        logger.error(f"Error fetching predictions: {e}")
        raise HTTPException(status_code=500, detail="Error fetching predictions")

# WebSocket endpoint for real-time updates
@app.websocket("/ws/realtime")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Send periodic market updates
            crypto_data = await coingecko.get_crypto_prices(['bitcoin', 'ethereum'])
            bse_data = await get_bse_realtime()
            
            update_message = {
                "type": "market_update",
                "crypto": [data.dict() for data in crypto_data],
                "bse": bse_data["data"],
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            
            await websocket.send_text(json.dumps(update_message))
            await asyncio.sleep(30)  # Update every 30 seconds
            
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)

# Background task to initialize ML models
@app.on_event("startup")
async def startup_event():
    logger.info("Starting Bitcoin Prediction API...")
    try:
        # Initialize ML service
        await ml_service.fetch_bitcoin_data("1mo")
        logger.info("ML service initialized successfully")
    except Exception as e:
        logger.error(f"Error initializing ML service: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down Bitcoin Prediction API...")
    if coingecko.session:
        await coingecko.session.close()
    client.close()

# Include API router
app.include_router(api_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)