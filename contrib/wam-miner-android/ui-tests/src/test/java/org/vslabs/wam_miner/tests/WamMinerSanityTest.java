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
	private Map<String, By> configLocators;

	@BeforeClass
	public void loadLayouts() {
		mainLocators = LayoutIdParser.parseLayoutIds("activity_main.xml");
		dialogLocators = LayoutIdParser.parseLayoutIds("dialog_about.xml");
		configLocators = LayoutIdParser.parseLayoutIds("activity_config.xml");
	}

	@BeforeMethod
	public void setUp() throws MalformedURLException {
		String apkPath = System.getProperty("apk.path");

		UiAutomator2Options options = new UiAutomator2Options().setPlatformName("Android")
				.setAutomationName("UiAutomator2").setAppPackage("org.vslabs.wam_miner")
				.setAppActivity("org.vslabs.wam_miner.SplashActivity").setAppWaitActivity("org.vslabs.wam_miner.*")
				.setAutoGrantPermissions(true);

		if (apkPath != null && !apkPath.isEmpty()) {
			options.setApp(apkPath);
		}

		driver = new AndroidDriver(URI.create("http://127.0.0.1:4723/").toURL(), options);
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

		// Wait until background config check enables Get Started button
		WebElement getStartedBtn = wait
				.until(ExpectedConditions.elementToBeClickable(mainLocators.get("getStartedBtn")));
		Assert.assertTrue(getStartedBtn.isEnabled(), "Get Started button disabled");

		// 3. Open About dialog and verify parsed elements
		driver.findElement(mainLocators.get("aboutBtn")).click();

		WebElement versionTxt = wait
				.until(ExpectedConditions.visibilityOfElementLocated(dialogLocators.get("txt_dialog_version")));
		Assert.assertTrue(versionTxt.isDisplayed(), "Dialog version text missing");
		Assert.assertTrue(driver.findElement(dialogLocators.get("txt_dialog_build")).isDisplayed(),
				"Dialog build text missing");
		Assert.assertTrue(driver.findElement(dialogLocators.get("btn_dialog_core")).isDisplayed(),
				"Wam Core button missing");
		Assert.assertTrue(driver.findElement(dialogLocators.get("btn_dialog_dev")).isDisplayed(),
				"Android dev button missing");
	}

	@Test(description = "Verify navigation to ConfigActivity, form validation, core controls, and saving config")
	public void testConfigScreenAndValidation() {
		// 1. Wait for MainActivity and navigate to ConfigActivity
		wait.until(ExpectedConditions.visibilityOfElementLocated(mainLocators.get("main")));
		WebElement getStartedBtn = wait
				.until(ExpectedConditions.elementToBeClickable(mainLocators.get("getStartedBtn")));
		getStartedBtn.click();

		// 2. Verify ConfigActivity renders
		WebElement topBar = wait
				.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("topBarTitle")));
		Assert.assertTrue(topBar.isDisplayed(), "ConfigActivity top bar did not load");
		Assert.assertTrue(driver.findElement(configLocators.get("config_hwinfo")).isDisplayed(),
				"Config HW info missing");

		WebElement addressInput = driver.findElement(configLocators.get("input_address"));
		WebElement stratumInput = driver.findElement(configLocators.get("input_stratum"));
		WebElement portInput = driver.findElement(configLocators.get("input_port"));
		WebElement workerInput = driver.findElement(configLocators.get("input_worker"));
		WebElement saveBtn = driver.findElement(configLocators.get("saveConfigBtn"));

		// 3. Test validation: trigger invalid wallet address error
		addressInput.clear();
		addressInput.sendKeys("invalid_wallet_address");
		saveBtn.click();

		WebElement addressError = wait
				.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("error_address")));
		Assert.assertEquals(addressError.getText(), "Please provide a valid WAM wallet address.");

		// 4. Fill valid inputs (matches WAM address regex: 'W' + 33 Base58 chars)
		addressInput.clear();
		addressInput.sendKeys("W123456789ABCDEFGHJKLMNPQRSTUVWXYZ");

		stratumInput.clear();
		stratumInput.sendKeys("pool.wamcoin.org");

		portInput.clear();
		portInput.sendKeys("3333");

		workerInput.clear();
		workerInput.sendKeys("android_worker_1");

		// 5. Test core increment/decrement buttons (if device has > 1 core)
		WebElement coresText = driver.findElement(configLocators.get("input_cores"));
		WebElement corePlusBtn = driver.findElement(configLocators.get("coreplus"));
		WebElement coreMinusBtn = driver.findElement(configLocators.get("coreminus"));

		if (corePlusBtn.isEnabled()) {
			int initialCores = Integer.parseInt(coresText.getText().trim());
			corePlusBtn.click();
			Assert.assertEquals(Integer.parseInt(coresText.getText().trim()), initialCores + 1,
					"Core count did not increment");
			Assert.assertTrue(coreMinusBtn.isEnabled(), "Minus button should be enabled when cores > 1");
		}

		// 6. Save valid configuration and ensure no validation errors remain visible
		saveBtn.click();
		Assert.assertTrue(
				driver.findElements(configLocators.get("error_address")).isEmpty()
						|| !driver.findElement(configLocators.get("error_address")).isDisplayed(),
				"Address error should be hidden");
		Assert.assertTrue(
				driver.findElements(configLocators.get("error_worker")).isEmpty()
						|| !driver.findElement(configLocators.get("error_worker")).isDisplayed(),
				"Worker error should be hidden");
	}
	
    @Test(description = "Verify all validation error messages and auto-clear behavior on ConfigActivity")
    public void testConfigFormValidationErrors() {
        // 1. Navigate to ConfigActivity
        wait.until(ExpectedConditions.visibilityOfElementLocated(mainLocators.get("main")));
        wait.until(ExpectedConditions.elementToBeClickable(mainLocators.get("getStartedBtn"))).click();
        wait.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("topBarTitle")));

        WebElement addressInput = driver.findElement(configLocators.get("input_address"));
        WebElement stratumInput = driver.findElement(configLocators.get("input_stratum"));
        WebElement portInput = driver.findElement(configLocators.get("input_port"));
        WebElement workerInput = driver.findElement(configLocators.get("input_worker"));
        WebElement saveBtn = driver.findElement(configLocators.get("saveConfigBtn"));

        // Ensure all fields start empty
        addressInput.clear();
        stratumInput.clear();
        portInput.clear();
        workerInput.clear();

        // 2. Test blank wallet address error
        saveBtn.click();
        WebElement addressError = wait.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("error_address")));
        Assert.assertEquals(addressError.getText(), "Wallet address cannot be blank!");

        // 3. Test invalid wallet address format error (and verify previous error auto-clears on typing)
        addressInput.sendKeys("invalid_address_123");
        Assert.assertTrue(driver.findElements(configLocators.get("error_address")).isEmpty(),
                "error_address should hide immediately when user edits input_address");

        saveBtn.click();
        addressError = wait.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("error_address")));
        Assert.assertEquals(addressError.getText(), "Please provide a valid WAM wallet address.");

        // 4. Enter valid wallet address and test blank Stratum URL error
        addressInput.clear();
        addressInput.sendKeys("W123456789ABCDEFGHJKLMNPQRSTUVWXYZ");
        saveBtn.click();

        WebElement stratumError = wait.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("error_stratum")));
        Assert.assertEquals(stratumError.getText(), "Stratum URL cannot be blank");

        // 5. Enter Stratum URL and test blank Port error
        stratumInput.sendKeys("pool.wamcoin.org");
        Assert.assertTrue(driver.findElements(configLocators.get("error_stratum")).isEmpty(),
                "error_stratum should hide immediately when user edits input_stratum");

        saveBtn.click();
        WebElement portError = wait.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("error_port")));
        Assert.assertEquals(portError.getText(), "port cannot be blank!");

        // 6. Enter Port and test invalid Worker Name error (special characters not allowed)
        portInput.sendKeys("3333");
        Assert.assertTrue(driver.findElements(configLocators.get("error_port")).isEmpty(),
                "error_port should hide immediately when user edits input_port");

        workerInput.sendKeys("invalid@worker!");
        saveBtn.click();

        WebElement workerError = wait.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("error_worker")));
        Assert.assertEquals(workerError.getText(),
                "Only letters, numbers and hyphen(-), underscore( _ ) are allowed in worker name");

        // 7. Verify worker error clears when corrected
        workerInput.clear();
        workerInput.sendKeys("valid_worker-01");
        Assert.assertTrue(driver.findElements(configLocators.get("error_worker")).isEmpty(),
                "error_worker should hide immediately when user edits input_worker");
    }


	@AfterMethod(alwaysRun = true)
	public void tearDown() {
		if (driver != null) {
			driver.quit();
		}
	}
}
