#!/usr/bin/env python3
"""
Comprehensive Backend API Testing for Bitcoin Price Prediction Application
Tests all endpoints: crypto realtime, BSE realtime, historical data, and prediction API
"""

import requests
import json
import sys
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any

class BitcoinPredictionAPITester:
    def __init__(self, base_url: str = "https://priceoracle-2.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_base = f"{base_url}/api"
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []
        
    def log_test(self, name: str, success: bool, details: str = "", response_data: Any = None):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            
        result = {
            "test_name": name,
            "success": success,
            "details": details,
            "response_data": response_data,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        self.test_results.append(result)
        
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} - {name}")
        if details:
            print(f"    Details: {details}")
        if not success and response_data:
            print(f"    Response: {response_data}")
        print()

    def test_api_root(self) -> bool:
        """Test API root endpoint"""
        try:
            response = requests.get(f"{self.api_base}/", timeout=10)
            success = response.status_code == 200
            
            if success:
                data = response.json()
                expected_keys = ["message", "version"]
                has_keys = all(key in data for key in expected_keys)
                success = has_keys
                details = f"Status: {response.status_code}, Keys present: {has_keys}"
            else:
                details = f"Status: {response.status_code}"
                
            self.log_test("API Root Endpoint", success, details, response.json() if success else response.text)
            return success
            
        except Exception as e:
            self.log_test("API Root Endpoint", False, f"Exception: {str(e)}")
            return False

    def test_crypto_realtime(self) -> bool:
        """Test crypto realtime endpoint"""
        try:
            # Test default symbols
            response = requests.get(f"{self.api_base}/market/crypto/realtime", timeout=15)
            success = response.status_code == 200
            
            if success:
                data = response.json()
                required_keys = ["data", "timestamp"]
                has_structure = all(key in data for key in required_keys)
                
                if has_structure and data["data"]:
                    # Check first crypto data structure
                    crypto_item = data["data"][0]
                    crypto_keys = ["symbol", "price", "change_24h", "volume_24h", "timestamp"]
                    has_crypto_structure = all(key in crypto_item for key in crypto_keys)
                    success = has_crypto_structure
                    details = f"Status: {response.status_code}, Items: {len(data['data'])}, Structure valid: {has_crypto_structure}"
                else:
                    success = False
                    details = f"Status: {response.status_code}, Missing structure or empty data"
            else:
                details = f"Status: {response.status_code}"
                
            self.log_test("Crypto Realtime API", success, details, data if success else response.text)
            return success
            
        except Exception as e:
            self.log_test("Crypto Realtime API", False, f"Exception: {str(e)}")
            return False

    def test_crypto_realtime_custom_symbols(self) -> bool:
        """Test crypto realtime with custom symbols"""
        try:
            symbols = "bitcoin,ethereum,binancecoin"
            response = requests.get(f"{self.api_base}/market/crypto/realtime?symbols={symbols}", timeout=15)
            success = response.status_code == 200
            
            if success:
                data = response.json()
                expected_symbols = symbols.split(',')
                actual_symbols = [item['symbol'].lower() for item in data.get('data', [])]
                
                # Check if we got data for requested symbols (allowing for API fallbacks)
                has_data = len(data.get('data', [])) > 0
                success = has_data
                details = f"Status: {response.status_code}, Requested: {len(expected_symbols)}, Received: {len(actual_symbols)}"
            else:
                details = f"Status: {response.status_code}"
                
            self.log_test("Crypto Realtime Custom Symbols", success, details)
            return success
            
        except Exception as e:
            self.log_test("Crypto Realtime Custom Symbols", False, f"Exception: {str(e)}")
            return False

    def test_bse_realtime(self) -> bool:
        """Test BSE realtime endpoint"""
        try:
            response = requests.get(f"{self.api_base}/market/bse/realtime", timeout=10)
            success = response.status_code == 200
            
            if success:
                data = response.json()
                required_keys = ["data", "timestamp"]
                has_structure = all(key in data for key in required_keys)
                
                if has_structure and data["data"]:
                    # Check BSE data structure
                    bse_item = data["data"][0]
                    bse_keys = ["symbol", "price", "change_24h", "volume_24h", "timestamp"]
                    has_bse_structure = all(key in bse_item for key in bse_keys)
                    
                    # Check for expected BSE symbols
                    symbols = [item['symbol'] for item in data['data']]
                    expected_symbols = ['SENSEX', 'NIFTY50', 'BANKNIFTY']
                    has_expected_symbols = any(symbol in symbols for symbol in expected_symbols)
                    
                    success = has_bse_structure and has_expected_symbols
                    details = f"Status: {response.status_code}, Items: {len(data['data'])}, Structure: {has_bse_structure}, Expected symbols: {has_expected_symbols}"
                else:
                    success = False
                    details = f"Status: {response.status_code}, Missing structure or empty data"
            else:
                details = f"Status: {response.status_code}"
                
            self.log_test("BSE Realtime API", success, details)
            return success
            
        except Exception as e:
            self.log_test("BSE Realtime API", False, f"Exception: {str(e)}")
            return False

    def test_crypto_historical(self) -> bool:
        """Test crypto historical data endpoint"""
        try:
            symbol = "bitcoin"
            response = requests.get(f"{self.api_base}/market/crypto/historical/{symbol}?days=7", timeout=20)
            success = response.status_code == 200
            
            if success:
                data = response.json()
                required_keys = ["data", "symbol", "interval"]
                has_structure = all(key in data for key in required_keys)
                
                if has_structure and data["data"]:
                    # Check candle data structure
                    candle = data["data"][0]
                    candle_keys = ["timestamp", "open", "high", "low", "close", "volume"]
                    has_candle_structure = all(key in candle for key in candle_keys)
                    
                    success = has_candle_structure
                    details = f"Status: {response.status_code}, Candles: {len(data['data'])}, Structure: {has_candle_structure}, Symbol: {data.get('symbol')}"
                else:
                    success = False
                    details = f"Status: {response.status_code}, Missing structure or empty data"
            else:
                details = f"Status: {response.status_code}"
                
            self.log_test("Crypto Historical Data", success, details)
            return success
            
        except Exception as e:
            self.log_test("Crypto Historical Data", False, f"Exception: {str(e)}")
            return False

    def test_prediction_api(self) -> bool:
        """Test Bitcoin price prediction endpoint"""
        try:
            # Create future timestamp (1 hour from now)
            future_time = datetime.now(timezone.utc) + timedelta(hours=1)
            target_timestamp = future_time.isoformat()
            
            prediction_request = {
                "target_timestamp": target_timestamp,
                "timezone": "Asia/Kolkata",
                "currency": "USD",
                "model": "auto",
                "confidence_level": 0.95
            }
            
            response = requests.post(
                f"{self.api_base}/predict",
                json=prediction_request,
                headers={"Content-Type": "application/json"},
                timeout=60  # Longer timeout for ML processing
            )
            
            success = response.status_code == 200
            
            if success:
                data = response.json()
                required_keys = ["id", "predicted_price", "currency", "target_timestamp", 
                               "model", "confidence_interval", "point_estimate_time", "evaluation"]
                has_structure = all(key in data for key in required_keys)
                
                # Validate data types and ranges
                valid_price = isinstance(data.get("predicted_price"), (int, float)) and data.get("predicted_price") > 0
                valid_confidence = (isinstance(data.get("confidence_interval"), list) and 
                                 len(data.get("confidence_interval", [])) == 2)
                valid_currency = data.get("currency") == prediction_request["currency"]
                
                success = has_structure and valid_price and valid_confidence and valid_currency
                details = f"Status: {response.status_code}, Structure: {has_structure}, Price: ${data.get('predicted_price', 0):.2f}, Model: {data.get('model')}"
            else:
                details = f"Status: {response.status_code}"
                
            self.log_test("Bitcoin Price Prediction", success, details)
            return success
            
        except Exception as e:
            self.log_test("Bitcoin Price Prediction", False, f"Exception: {str(e)}")
            return False

    def test_prediction_validation(self) -> bool:
        """Test prediction API validation (past timestamp should fail)"""
        try:
            # Create past timestamp (should fail)
            past_time = datetime.now(timezone.utc) - timedelta(hours=1)
            target_timestamp = past_time.isoformat()
            
            prediction_request = {
                "target_timestamp": target_timestamp,
                "timezone": "Asia/Kolkata",
                "currency": "USD",
                "model": "auto",
                "confidence_level": 0.95
            }
            
            response = requests.post(
                f"{self.api_base}/predict",
                json=prediction_request,
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            
            # Should return 400 for past timestamp
            success = response.status_code == 400
            details = f"Status: {response.status_code} (Expected 400 for past timestamp)"
            
            self.log_test("Prediction Validation (Past Timestamp)", success, details)
            return success
            
        except Exception as e:
            self.log_test("Prediction Validation (Past Timestamp)", False, f"Exception: {str(e)}")
            return False

    def test_predictions_history(self) -> bool:
        """Test predictions history endpoint"""
        try:
            response = requests.get(f"{self.api_base}/predictions?limit=5", timeout=10)
            success = response.status_code == 200
            
            if success:
                data = response.json()
                is_list = isinstance(data, list)
                success = is_list
                details = f"Status: {response.status_code}, Is list: {is_list}, Count: {len(data) if is_list else 0}"
            else:
                details = f"Status: {response.status_code}"
                
            self.log_test("Predictions History", success, details)
            return success
            
        except Exception as e:
            self.log_test("Predictions History", False, f"Exception: {str(e)}")
            return False

    def run_all_tests(self) -> Dict[str, Any]:
        """Run all backend API tests"""
        print("🚀 Starting Bitcoin Prediction API Tests")
        print(f"📍 Testing endpoint: {self.base_url}")
        print("=" * 60)
        
        # Run all tests
        test_methods = [
            self.test_api_root,
            self.test_crypto_realtime,
            self.test_crypto_realtime_custom_symbols,
            self.test_bse_realtime,
            self.test_crypto_historical,
            self.test_prediction_api,
            self.test_prediction_validation,
            self.test_predictions_history
        ]
        
        for test_method in test_methods:
            try:
                test_method()
                time.sleep(1)  # Brief pause between tests
            except Exception as e:
                print(f"❌ CRITICAL ERROR in {test_method.__name__}: {str(e)}")
        
        # Generate summary
        success_rate = (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0
        
        print("=" * 60)
        print(f"📊 TEST SUMMARY")
        print(f"✅ Passed: {self.tests_passed}/{self.tests_run}")
        print(f"📈 Success Rate: {success_rate:.1f}%")
        
        if success_rate < 70:
            print("⚠️  WARNING: Low success rate - major issues detected")
        elif success_rate < 90:
            print("⚠️  CAUTION: Some issues detected")
        else:
            print("🎉 EXCELLENT: Most tests passing")
        
        return {
            "total_tests": self.tests_run,
            "passed_tests": self.tests_passed,
            "success_rate": success_rate,
            "test_results": self.test_results,
            "summary": "Backend API testing completed",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

def main():
    """Main test execution"""
    tester = BitcoinPredictionAPITester()
    results = tester.run_all_tests()
    
    # Save results to file
    with open('/app/backend_test_results.json', 'w') as f:
        json.dump(results, f, indent=2)
    
    # Return appropriate exit code
    return 0 if results["success_rate"] >= 70 else 1

if __name__ == "__main__":
    sys.exit(main())