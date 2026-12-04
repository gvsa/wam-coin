package org.vslabs.wam_miner.tests;

import java.net.MalformedURLException;
import java.net.URI;
import java.time.Duration;
import java.util.Map;

import org.openqa.selenium.By;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.support.ui.ExpectedConditions;
import org.openqa.selenium.support.ui.WebDriverWait;
import org.testng.Assert;
import org.testng.annotations.AfterMethod;
import org.testng.annotations.BeforeClass;
import org.testng.annotations.BeforeMethod;
import org.testng.annotations.Test;
import org.vslabs.wam_miner.utils.LayoutIdParser;

import io.appium.java_client.android.AndroidDriver;
import io.appium.java_client.android.options.UiAutomator2Options;

public class WamMinerSanityTest {

    private AndroidDriver driver;
    private WebDriverWait wait;
    private Map<String, By> mainLocators;
    private Map<String, By> dialogLocators;

    @BeforeClass
    public void loadLayouts() {
        mainLocators = LayoutIdParser.parseLayoutIds("activity_main.xml");
        // Update filename below if your about dialog layout has a different name
        dialogLocators = LayoutIdParser.parseLayoutIds("dialog_about.xml");
    }

    @BeforeMethod
    public void setUp() throws MalformedURLException {
        String apkPath = System.getProperty("apk.path");

        UiAutomator2Options options = new UiAutomator2Options()
                .setPlatformName("Android")
                .setAutomationName("UiAutomator2")
                .setAppPackage("org.vslabs.wam_miner")
                .setAppActivity("org.vslabs.wam_miner.SplashActivity")
                .setAppWaitActivity("org.vslabs.wam_miner.*")
                .setAutoGrantPermissions(true);

        if (apkPath != null && !apkPath.isEmpty()) {
            options.setApp(apkPath);
        }

        driver = new AndroidDriver(URI.create("http://127.0.0.1:4723/wd/hub").toURL(), options);
        wait = new WebDriverWait(driver, Duration.ofSeconds(20));
    }

    @Test(description = "Verify app launches past splash, renders MainActivity, and opens About dialog")
    public void testAppSanity() {
        // 1. Wait for MainActivity container
        WebElement mainView = wait.until(ExpectedConditions.visibilityOfElementLocated(mainLocators.get("main")));
        Assert.assertTrue(mainView.isDisplayed(), "Main screen did not load after SplashActivity");

        // 2. Verify MainActivity parsed elements
        Assert.assertTrue(driver.findElement(mainLocators.get("app_title")).isDisplayed(), "App title missing");
        Assert.assertTrue(driver.findElement(mainLocators.get("hwinfo")).isDisplayed(), "Hardware info missing");
        Assert.assertTrue(driver.findElement(mainLocators.get("getStartedBtn")).isEnabled(), "Get Started button disabled");

        // 3. Open About dialog and verify parsed elements
        driver.findElement(mainLocators.get("aboutBtn")).click();

        WebElement versionTxt = wait.until(ExpectedConditions.visibilityOfElementLocated(dialogLocators.get("txt_dialog_version")));
        Assert.assertTrue(versionTxt.isDisplayed(), "Dialog version text missing");
        Assert.assertTrue(driver.findElement(dialogLocators.get("txt_dialog_build")).isDisplayed(), "Dialog build text missing");
        Assert.assertTrue(driver.findElement(dialogLocators.get("btn_dialog_core")).isDisplayed(), "Wam Core button missing");
        Assert.assertTrue(driver.findElement(dialogLocators.get("btn_dialog_dev")).isDisplayed(), "Android dev button missing");
    }

    @AfterMethod(alwaysRun = true)
    public void tearDown() {
        if (driver != null) {
            driver.quit();
        }
    }
}
