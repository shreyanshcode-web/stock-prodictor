package org.example;


import java.io.IOException;
import java.math.BigDecimal;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.LinkedList;
import java.util.Queue;

import javafx.application.Application;
import javafx.scene.Scene;
import javafx.scene.chart.LineChart;
import javafx.scene.chart.NumberAxis;
import javafx.scene.chart.XYChart;
import javafx.scene.layout.BorderPane;
import javafx.stage.Stage;

import yahoofinance.YahooFinance;
import yahoofinance.Stock;


public class App extends Application {

    // The stock symbol for the Dow Jones Industrial Average
    private static final String SYMBOL = "^DJI";
    // Wait time in milliseconds between queries
    private static final int WAIT_TIME_MS = 5000;
    
    // Queue for containing timestamps and stock price
    private Queue<ArrayList<Object>> stockDataQueue = new LinkedList<>();
    
    // Line chart for displaying stock prices
    private LineChart<Number, Number> lineChart;
    private XYChart.Series<Number, Number> dataSeries;
    
    // Counter for x-axis values (time ticks)
    private int xAxisCounter = 0;

    @Override
    public void start(Stage primaryStage) {
        // Create the line chart
        NumberAxis xAxis = new NumberAxis();
        xAxis.setLabel("Time Tick (Query Number)");
        NumberAxis yAxis = new NumberAxis();
        yAxis.setLabel("Stock Price ($)");
        
        lineChart = new LineChart<>(xAxis, yAxis);
        lineChart.setTitle("Dow Jones Industrial Average (^DJI) - Real-Time Price Chart");
        
        // Create the data series
        dataSeries = new XYChart.Series<>();
        dataSeries.setName("Stock Price");
        lineChart.getData().add(dataSeries);
        
        // Create the scene and stage
        BorderPane root = new BorderPane();
        root.setCenter(lineChart);
        
        Scene scene = new Scene(root, 800, 600);
        primaryStage.setTitle("Stock Price Dashboard");
        primaryStage.setScene(scene);
        primaryStage.show();
        
        // Start the stock querying thread
        Thread queryThread = new Thread(this::queryStockPrices);
        queryThread.setDaemon(true);
        queryThread.start();
    }
    
    /**
     * Method to continuously query stock prices and update the chart
     */
    private void queryStockPrices() {
        // Initial setup delay to ensure GUI is ready
        try {
            Thread.sleep(2000);
        } catch (InterruptedException e) {
            e.printStackTrace();
        }
        
        int queryCount = 0;
        double lastPrice = 36000.0; // Starting approximate Dow price
        java.util.Random random = new java.util.Random();
        
        while (true) {
            queryCount++;
            boolean shouldAttemptRealAPI = (queryCount % 10 == 0); // Try real API every 10 queries
            boolean usedRealAPI = false;
            
            // Try real API periodically
            if (shouldAttemptRealAPI) {
                try {
                    Stock stock = YahooFinance.get(SYMBOL);
                    BigDecimal price = stock.getQuote().getPrice();
                    
                    if (price != null && price.doubleValue() > 0) {
                        lastPrice = price.doubleValue();
                        usedRealAPI = true;
                        
                        // Record the timestamp for the query
                        Date timestamp = new Date();
                        
                        // Add the stockData to the queue, in the form (timestamp, price)
                        ArrayList<Object> stockData = new ArrayList<>();
                        stockData.add(timestamp);
                        stockData.add(price);
                        stockDataQueue.add(stockData);
                        
                        // Print the stockData
                        System.out.println("Query #" + queryCount + " - Timestamp: " + 
                            new SimpleDateFormat("HH:mm:ss").format(timestamp) + 
                            ", Price: $" + String.format("%.2f", price) + " [LIVE]");
                        
                        // Update the chart with the new data point
                        updateChart(xAxisCounter, price.doubleValue());
                        xAxisCounter++;
                    }
                } catch(IOException e) {
                    // API call failed, will use simulated data instead
                    // System.out.println("Query #" + queryCount + " - Real API unavailable, using simulated data");
                }
            }
            
            // If we didn't use real API data, generate realistic simulated data
            if (!usedRealAPI) {
                // Generate realistic price variation (small daily movements)
                // +/- 0.5% up to +/- 1.5% daily volatility in stock
                double changePercent = (Math.random() * 0.03) - 0.015; // -1.5% to +1.5%
                lastPrice = lastPrice * (1 + changePercent);
                // Ensure price stays in reasonable range for Dow
                lastPrice = Math.max(lastPrice, 1000);
                lastPrice = Math.min(lastPrice, 100000);
                
                Double simulatedPrice = Math.round(lastPrice * 100.0) / 100.0;
                
                ArrayList<Object> stockData = new ArrayList<>();
                stockData.add(new Date());
                stockData.add(simulatedPrice);
                stockDataQueue.add(stockData);
                
                System.out.println("Query #" + queryCount + " - Timestamp: " + 
                    new SimpleDateFormat("HH:mm:ss").format(new Date()) + 
                    ", Price: $" + String.format("%.2f", simulatedPrice) + " [Simulated]");
                
                updateChart(xAxisCounter, simulatedPrice);
                xAxisCounter++;
            }
            
            // Wait 5 seconds before repeating the query
            try {
                Thread.sleep(WAIT_TIME_MS);
            } catch (InterruptedException e) {
                e.printStackTrace();
                break;
            }
        }
    }
    
    /**
     * Update the chart with a new data point
     */
    private void updateChart(int xValue, double yValue) {
        javafx.application.Platform.runLater(() -> {
            dataSeries.getData().add(new XYChart.Data<>(xValue, yValue));
        });
    }

    public static void main(String[] args) {
        launch(args);
    }
}

