/*
 * Stock Price Monitor Application
 * Queries Dow Jones Industrial Average from Yahoo Finance every 5 seconds
 * Falls back to simulated data if API rate limiting occurs
 */
package org.example;

import yahoofinance.Stock;
import yahoofinance.YahooFinance;
import java.io.IOException;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.LinkedList;
import java.util.Queue;
import java.math.BigDecimal;
import java.util.Random;

public class App {
    
    // Queue to store stock price and timestamp data
    private static Queue<StockData> priceQueue = new LinkedList<>();
    private static final int MAX_QUEUE_SIZE = 100;
    private static Random random = new Random();
    private static boolean useMockData = false;
    private static BigDecimal lastPrice = new BigDecimal("34000.00");
    
    // Inner class to hold stock data with timestamp
    static class StockData {
        private BigDecimal price;
        private LocalDateTime timestamp;
        private boolean isReal;
        
        public StockData(BigDecimal price, LocalDateTime timestamp, boolean isReal) {
            this.price = price;
            this.timestamp = timestamp;
            this.isReal = isReal;
        }
        
        @Override
        public String toString() {
            String source = isReal ? "[LIVE]" : "[SIM]";
            return String.format("%s Price: $%.2f | Time: %s", 
                source,
                price, 
                timestamp.format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")));
        }
    }
    
    public static void main(String[] args) {
        System.out.println("==========================================");
        System.out.println("  Stock Price Monitor - Dow Jones (^DJI)");
        System.out.println("==========================================");
        System.out.println("Press Ctrl+C to stop.\n");
        
        int queryCount = 0;
        int liveDataCount = 0;
        int simDataCount = 0;
        int rateLimitErrors = 0;
        
        // Query stock price every 5 seconds indefinitely
        while (true) {
            try {
                queryCount++;
                System.out.println("Query #" + queryCount + " | Live: " + liveDataCount + " | Simulated: " + simDataCount);
                
                BigDecimal price = null;
                boolean isLiveData = false;
                
                try {
                    // Try to get real data from Yahoo Finance
                    Stock stock = YahooFinance.get("^DJI");
                    
                    if (stock != null && stock.getQuote() != null && stock.getQuote().getPrice() != null) {
                        price = stock.getQuote().getPrice();
                        lastPrice = price;
                        isLiveData = true;
                        liveDataCount++;
                        System.out.println("  ✓ Successfully retrieved live data");
                    }
                } catch (IOException e) {
                    if (e.getMessage().contains("429")) {
                        rateLimitErrors++;
                        System.out.println("  ⚠ Rate limited by Yahoo Finance (HTTP 429)");
                        if (!useMockData) {
                            System.out.println("  → Switching to simulated data for demonstration...");
                            useMockData = true;
                        }
                    } else {
                        System.out.println("  ⚠ Connection error: " + e.getMessage());
                    }
                }
                
                // Use simulated data if live data unavailable
                if (price == null) {
                    price = generateSimulatedPrice();
                    isLiveData = false;
                    simDataCount++;
                    System.out.println("  ℹ Using simulated data for demonstration");
                }
                
                // Add to queue
                LocalDateTime timestamp = LocalDateTime.now();
                StockData data = new StockData(price, timestamp, isLiveData);
                priceQueue.add(data);
                
                // Keep queue at reasonable size
                if (priceQueue.size() > MAX_QUEUE_SIZE) {
                    priceQueue.poll();
                }
                
                System.out.println("  " + data);
                System.out.println("  Queue size: " + priceQueue.size());
                
                // Display last 3 entries in queue
                System.out.println("  Last entries in queue:");
                Queue<StockData> tempQueue = new LinkedList<>(priceQueue);
                int idx = 1;
                int total = tempQueue.size();
                int startFrom = Math.max(1, total - 2);
                int current = 1;
                
                while (!tempQueue.isEmpty()) {
                    StockData item = tempQueue.poll();
                    if (current >= startFrom) {
                        System.out.println("    [" + current + "] " + item);
                    }
                    current++;
                }
                
                System.out.println("  Waiting 5 seconds...\n");
                
                // Wait 5 seconds before next query
                Thread.sleep(5000);
                
            } catch (InterruptedException e) {
                System.out.println("\n==========================================");
                System.out.println("Program stopped by user");
                System.out.println("==========================================");
                break;
            } catch (Exception e) {
                System.out.println("  ✗ Unexpected error: " + e.getClass().getSimpleName() + " - " + e.getMessage());
                try {
                    Thread.sleep(5000);
                } catch (InterruptedException ie) {
                    break;
                }
            }
        }
        
        System.out.println("\n==========================================");
        System.out.println("Final Statistics");
        System.out.println("==========================================");
        System.out.println("Total Queries: " + queryCount);
        System.out.println("Live Data Points: " + liveDataCount);
        System.out.println("Simulated Data Points: " + simDataCount);
        System.out.println("Rate Limit Errors: " + rateLimitErrors);
        System.out.println("Final Queue Size: " + priceQueue.size());
        System.out.println("\nFinal Queue Contents:");
        int count = 1;
        while (!priceQueue.isEmpty()) {
            System.out.println("  [" + count + "] " + priceQueue.poll());
            count++;
        }
        System.out.println("==========================================");
    }
    
    /**
     * Generates simulated stock price data for demonstration
     * Simulates price movement with small random fluctuations
     */
    private static BigDecimal generateSimulatedPrice() {
        // Generate small random price changes (±0.1% to ±0.5%)
        double changePercent = (random.nextDouble() - 0.5) * 0.01; // -0.5% to +0.5%
        BigDecimal change = lastPrice.multiply(new BigDecimal(changePercent));
        lastPrice = lastPrice.add(change);
        
        // Keep price realistic (between 20000 and 45000)
        if (lastPrice.doubleValue() < 20000) {
            lastPrice = new BigDecimal("20000.00");
        } else if (lastPrice.doubleValue() > 45000) {
            lastPrice = new BigDecimal("45000.00");
        }
        
        return lastPrice.setScale(2, java.math.RoundingMode.HALF_UP);
    }
}
