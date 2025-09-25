import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import useWebSocket from 'react-use-websocket';
import { format } from 'date-fns';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, CandlestickChart } from 'recharts';
import { Calendar } from './components/ui/calendar';
import { Button } from './components/ui/button';
import { Input } from './components/ui/input';
import { Label } from './components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './components/ui/select';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './components/ui/card';
import { Badge } from './components/ui/badge';
import { Separator } from './components/ui/separator';
import { Slider } from './components/ui/slider';
import { Switch } from './components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from './components/ui/tabs';
import { toast } from 'sonner';
import { Toaster } from './components/ui/toaster';
import './App.css';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API_BASE = `${BACKEND_URL}/api`;
const WS_URL = `${BACKEND_URL.replace('https://', 'wss://').replace('http://', 'ws://')}/ws/realtime`;

function App() {
  // State management
  const [currentTime, setCurrentTime] = useState(new Date());
  const [cryptoData, setCryptoData] = useState([]);
  const [bseData, setBseData] = useState([]);
  const [selectedDate, setSelectedDate] = useState(null);
  const [selectedCurrency, setSelectedCurrency] = useState('USD');
  const [selectedModel, setSelectedModel] = useState('auto');
  const [confidenceLevel, setConfidenceLevel] = useState(95);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [predictionResult, setPredictionResult] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [chartData, setChartData] = useState([]);
  const [selectedTimeRange, setSelectedTimeRange] = useState('7D');
  const [selectedCrypto, setSelectedCrypto] = useState('bitcoin');

  // WebSocket connection for real-time data
  const { lastMessage, connectionStatus, readyState } = useWebSocket(WS_URL, {
    shouldReconnect: () => true,
    reconnectAttempts: 10,
    reconnectInterval: 3000,
  });

  // Update current time every 50ms for milliseconds display
  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date());
    }, 50);
    return () => clearInterval(timer);
  }, []);

  // Handle WebSocket messages
  useEffect(() => {
    if (lastMessage !== null) {
      try {
        const message = JSON.parse(lastMessage.data);
        if (message.type === 'market_update') {
          setCryptoData(message.crypto || []);
          setBseData(message.bse || []);
        } else if (message.type === 'prediction_update') {
          setPredictionResult(message.data);
        }
      } catch (error) {
        console.error('Error parsing WebSocket message:', error);
      }
    }
  }, [lastMessage]);

  // Fetch initial data
  useEffect(() => {
    fetchCryptoData();
    fetchBSEData();
    fetchChartData();
  }, []);

  // Fetch crypto data
  const fetchCryptoData = async () => {
    try {
      const response = await axios.get(`${API_BASE}/market/crypto/realtime?symbols=bitcoin,ethereum,binancecoin,cardano,solana`);
      setCryptoData(response.data.data);
    } catch (error) {
      console.error('Error fetching crypto data:', error);
      toast.error('Failed to fetch crypto data');
    }
  };

  // Fetch BSE data
  const fetchBSEData = async () => {
    try {
      const response = await axios.get(`${API_BASE}/market/bse/realtime`);
      setBseData(response.data.data);
    } catch (error) {
      console.error('Error fetching BSE data:', error);
      toast.error('Failed to fetch BSE data');
    }
  };

  // Fetch chart data
  const fetchChartData = async () => {
    try {
      const daysMap = { '1D': 1, '7D': 7, '30D': 30, '1Y': 365 };
      const days = daysMap[selectedTimeRange] || 7;
      
      const response = await axios.get(`${API_BASE}/market/crypto/historical/${selectedCrypto}?days=${days}`);
      const processedData = response.data.data.map(candle => ({
        timestamp: candle.timestamp,
        price: candle.close,
        volume: candle.volume,
        date: new Date(candle.timestamp).toLocaleDateString()
      }));
      setChartData(processedData);
    } catch (error) {
      console.error('Error fetching chart data:', error);
      toast.error('Failed to fetch chart data');
    }
  };

  // Update chart when crypto or time range changes
  useEffect(() => {
    fetchChartData();
  }, [selectedCrypto, selectedTimeRange]);

  // Handle prediction
  const handlePrediction = async () => {
    if (!selectedDate) {
      toast.error('Please select a future date');
      return;
    }

    setIsLoading(true);
    try {
      const targetTimestamp = selectedDate.toISOString();
      const requestData = {
        target_timestamp: targetTimestamp,
        timezone: 'Asia/Kolkata',
        currency: selectedCurrency,
        model: selectedModel,
        confidence_level: confidenceLevel / 100
      };

      const response = await axios.post(`${API_BASE}/predict`, requestData);
      setPredictionResult(response.data);
      toast.success('Prediction generated successfully!');
      
    } catch (error) {
      console.error('Error making prediction:', error);
      toast.error('Failed to generate prediction');
    } finally {
      setIsLoading(false);
    }
  };

  // Format time with milliseconds
  const formatTime = (date) => {
    const hours = date.getHours().toString().padStart(2, '0');
    const minutes = date.getMinutes().toString().padStart(2, '0');
    const seconds = date.getSeconds().toString().padStart(2, '0');
    const milliseconds = date.getMilliseconds().toString().padStart(3, '0');
    return `${hours}:${minutes}:${seconds}:${milliseconds}`;
  };

  // Format price with appropriate currency
  const formatPrice = (price, symbol = selectedCurrency) => {
    if (symbol === 'USD') {
      return `$${price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    }
    return `₹${price.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  // Format percentage change
  const formatChange = (change) => {
    const sign = change >= 0 ? '+' : '';
    return `${sign}${change.toFixed(2)}%`;
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 to-slate-100 font-sans">
      <Toaster />
      
      {/* Top Bar */}
      <div className="bg-white border-b border-slate-200 px-6 py-4 shadow-sm">
        <div className="flex justify-between items-center">
          <h1 className="text-2xl font-bold text-slate-800 tracking-tight">
            Bitcoin Price Oracle
          </h1>
          <div className="flex items-center space-x-4">
            <div className="text-sm text-slate-600">
              {format(currentTime, 'PPP')}
            </div>
            <div data-testid="live-clock" className="font-mono text-lg font-semibold text-slate-800 bg-slate-100 px-3 py-1 rounded-md">
              {formatTime(currentTime)}
            </div>
            <Badge variant={connectionStatus === 'Open' ? 'default' : 'destructive'} data-testid="connection-status">
              {connectionStatus === 'Open' ? 'Live' : 'Disconnected'}
            </Badge>
          </div>
        </div>
      </div>

      {/* Main Layout - 3 Columns */}
      <div className="flex h-[calc(100vh-80px)]">
        
        {/* Left Sidebar - Crypto Prices */}
        <div className="w-80 bg-white border-r border-slate-200 overflow-y-auto">
          <div className="p-4 border-b border-slate-100">
            <h2 className="text-lg font-semibold text-slate-800 flex items-center">
              <div className="w-2 h-2 bg-green-500 rounded-full mr-2 animate-pulse"></div>
              Live Crypto Prices
            </h2>
          </div>
          <div className="p-4 space-y-3">
            {cryptoData.map((crypto, index) => (
              <Card key={index} className="p-3 hover:shadow-md transition-shadow cursor-pointer" data-testid={`crypto-${crypto.symbol.toLowerCase()}`}>
                <div className="flex justify-between items-start mb-2">
                  <div>
                    <div className="font-semibold text-slate-800">{crypto.symbol}</div>
                    <div className="text-sm text-slate-500 capitalize">{crypto.symbol.toLowerCase().replace('btc', 'Bitcoin').replace('eth', 'Ethereum')}</div>
                  </div>
                  <Badge className={crypto.change_24h >= 0 ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}>
                    {formatChange(crypto.change_24h)}
                  </Badge>
                </div>
                <div className="flex justify-between items-center">
                  <div className="text-xl font-bold text-slate-800">
                    {formatPrice(crypto.price)}
                  </div>
                  <div className="w-16 h-8 bg-slate-100 rounded flex items-center justify-center">
                    <div className="text-xs text-slate-500">📈</div>
                  </div>
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  Vol: ${crypto.volume_24h?.toLocaleString() || '0'}
                </div>
              </Card>
            ))}
          </div>
        </div>

        {/* Center Column - Prediction Form & Charts */}
        <div className="flex-1 overflow-y-auto">
          <div className="p-6">
            
            {/* Prediction Form */}
            <Card className="mb-6" data-testid="prediction-form">
              <CardHeader>
                <CardTitle>Bitcoin Price Prediction</CardTitle>
                <CardDescription>
                  Predict future Bitcoin prices using advanced ML models
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-4">
                  
                  {/* Date Picker */}
                  <div>
                    <Label htmlFor="date">Target Date & Time</Label>
                    <Calendar
                      mode="single"
                      selected={selectedDate}
                      onSelect={setSelectedDate}
                      disabled={(date) => date < new Date()}
                      className="rounded-md border mt-1"
                      data-testid="date-picker"
                    />
                  </div>

                  {/* Currency Selector */}
                  <div>
                    <Label htmlFor="currency">Currency</Label>
                    <Select value={selectedCurrency} onValueChange={setSelectedCurrency}>
                      <SelectTrigger data-testid="currency-selector">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="USD">USD ($)</SelectItem>
                        <SelectItem value="INR">INR (₹)</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  {/* Model Selector */}
                  <div>
                    <Label htmlFor="model">Prediction Model</Label>
                    <Select value={selectedModel} onValueChange={setSelectedModel}>
                      <SelectTrigger data-testid="model-selector">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="auto">Auto</SelectItem>
                        <SelectItem value="Baseline(ARIMA)">Baseline (ARIMA)</SelectItem>
                        <SelectItem value="XGBoost">XGBoost</SelectItem>
                        <SelectItem value="LSTM-v1">LSTM v1</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  {/* Confidence Level */}
                  <div>
                    <Label>Confidence Level: {confidenceLevel}%</Label>
                    <Slider
                      value={[confidenceLevel]}
                      onValueChange={(value) => setConfidenceLevel(value[0])}
                      min={68}
                      max={99}
                      step={1}
                      className="mt-2"
                      data-testid="confidence-slider"
                    />
                  </div>
                </div>

                {/* Advanced Features Toggle */}
                <div className="flex items-center space-x-2 mb-4">
                  <Switch
                    checked={showAdvanced}
                    onCheckedChange={setShowAdvanced}
                    data-testid="advanced-toggle"
                  />
                  <Label>Advanced Features</Label>
                </div>

                {/* Advanced Features Section */}
                {showAdvanced && (
                  <div className="grid grid-cols-2 gap-4 mb-4 p-4 bg-slate-50 rounded-lg">
                    <div>
                      <Label htmlFor="btc-volume">BTC Volume Override</Label>
                      <Input type="number" placeholder="120000" />
                    </div>
                    <div>
                      <Label htmlFor="nifty">NIFTY Index</Label>
                      <Input type="number" placeholder="18500.23" />
                    </div>
                  </div>
                )}

                {/* Predict Button */}
                <Button 
                  onClick={handlePrediction} 
                  disabled={isLoading || !selectedDate}
                  className="w-full"
                  data-testid="predict-button"
                >
                  {isLoading ? 'Generating Prediction...' : 'Predict Price'}
                </Button>
              </CardContent>
            </Card>

            {/* Prediction Result */}
            {predictionResult && (
              <Card className="mb-6" data-testid="prediction-result">
                <CardHeader>
                  <CardTitle>Prediction Result</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div className="text-center">
                      <div className="text-3xl font-bold text-green-600" data-testid="predicted-price">
                        {formatPrice(predictionResult.predicted_price)}
                      </div>
                      <div className="text-sm text-slate-500">Predicted Price</div>
                    </div>
                    <div className="text-center">
                      <div className="text-lg font-semibold text-slate-700">
                        {formatPrice(predictionResult.confidence_interval[0])} - {formatPrice(predictionResult.confidence_interval[1])}
                      </div>
                      <div className="text-sm text-slate-500">Confidence Interval</div>
                    </div>
                    <div className="text-center">
                      <Badge variant="outline" data-testid="model-used">
                        {predictionResult.model}
                      </Badge>
                      <div className="text-sm text-slate-500 mt-1">
                        MAPE: {(predictionResult.evaluation?.mape * 100)?.toFixed(2)}%
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Charts Section */}
            <Tabs value="crypto" className="space-y-4">
              <TabsList className="grid w-full grid-cols-2">
                <TabsTrigger value="crypto" data-testid="crypto-chart-tab">Crypto Chart</TabsTrigger>
                <TabsTrigger value="bse" data-testid="bse-chart-tab">BSE Chart</TabsTrigger>
              </TabsList>

              <TabsContent value="crypto" className="space-y-4">
                <Card>
                  <CardHeader>
                    <div className="flex justify-between items-center">
                      <CardTitle>Live Crypto Chart</CardTitle>
                      <div className="flex space-x-2">
                        <Select value={selectedCrypto} onValueChange={setSelectedCrypto}>
                          <SelectTrigger className="w-32">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="bitcoin">Bitcoin</SelectItem>
                            <SelectItem value="ethereum">Ethereum</SelectItem>
                            <SelectItem value="binancecoin">BNB</SelectItem>
                          </SelectContent>
                        </Select>
                        
                        <div className="flex bg-slate-100 rounded-lg p-1">
                          {['1D', '7D', '30D', '1Y'].map((range) => (
                            <Button
                              key={range}
                              variant={selectedTimeRange === range ? 'default' : 'ghost'}
                              size="sm"
                              onClick={() => setSelectedTimeRange(range)}
                              data-testid={`timerange-${range.toLowerCase()}`}
                            >
                              {range}
                            </Button>
                          ))}
                        </div>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <div className="h-80" data-testid="crypto-chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis dataKey="date" />
                          <YAxis />
                          <Tooltip />
                          <Legend />
                          <Line 
                            type="monotone" 
                            dataKey="price" 
                            stroke="#2563eb" 
                            strokeWidth={2}
                            dot={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="bse">
                <Card>
                  <CardHeader>
                    <CardTitle>BSE/NSE Indices</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="h-80 flex items-center justify-center bg-slate-50 rounded-lg" data-testid="bse-chart">
                      <div className="text-slate-500">BSE Chart - Coming Soon</div>
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>
            </Tabs>
          </div>
        </div>

        {/* Right Sidebar - BSE Data */}
        <div className="w-80 bg-white border-l border-slate-200 overflow-y-auto">
          <div className="p-4 border-b border-slate-100">
            <h2 className="text-lg font-semibold text-slate-800 flex items-center">
              <div className="w-2 h-2 bg-blue-500 rounded-full mr-2 animate-pulse"></div>
              BSE/NSE Indices
            </h2>
          </div>
          <div className="p-4 space-y-3">
            {bseData.map((stock, index) => (
              <Card key={index} className="p-3 hover:shadow-md transition-shadow" data-testid={`bse-${stock.symbol.toLowerCase()}`}>
                <div className="flex justify-between items-start mb-2">
                  <div>
                    <div className="font-semibold text-slate-800">{stock.symbol}</div>
                    <div className="text-sm text-slate-500">Index</div>
                  </div>
                  <Badge className={stock.change_24h >= 0 ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}>
                    {formatChange(stock.change_24h)}
                  </Badge>
                </div>
                <div className="flex justify-between items-center">
                  <div className="text-xl font-bold text-slate-800">
                    {stock.price.toLocaleString('en-IN')}
                  </div>
                  <div className="w-16 h-8 bg-slate-100 rounded flex items-center justify-center">
                    <div className="text-xs text-slate-500">📊</div>
                  </div>
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  Vol: ₹{stock.volume_24h?.toLocaleString('en-IN') || '0'}
                </div>
              </Card>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;