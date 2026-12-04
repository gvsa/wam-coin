package org.vslabs.wam_miner.tests;

import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.MalformedURLException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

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

import com.google.gson.Gson;
import com.google.gson.JsonObject;

import io.appium.java_client.android.AndroidDriver;
import io.appium.java_client.android.nativekey.AndroidKey;
import io.appium.java_client.android.nativekey.KeyEvent;
import io.appium.java_client.android.options.UiAutomator2Options;

public class MiningActivityTest {

	private AndroidDriver driver;
	private WebDriverWait wait;
	private Map<String, By> mainLocators;
	private Map<String, By> configLocators;
	private JsonObject miningConfig;

	// Matches the periodic stats line emitted every 10s by MinerNativeService:
	// "[Native Engine] 123.45 H/s | Shares Acc: 2 | Rej: 0 | Blocks: 2 | Total
	// Hashes: 12345"
	// Track accepted shares from "[Native Engine] ... | Shares Acc: 2 | ..."
	private static final Pattern ACCEPTED_SHARES_PATTERN = Pattern.compile("Shares Acc:\\s*(\\d+)");
	private static final Pattern REJECTED_SHARES_PATTERN = Pattern.compile("Rej:\\s*(\\d+)");

	// Non-recoverable fatal errors (excludes transient socket resets that
	// auto-recover)
	private static final Pattern FATAL_LOG_ERROR_PATTERN = Pattern.compile(
			"(?i)(connection\\s+refused|invalid\\s+address|auth\\s+failed|unauthorized|out\\s+of\\s+memory|fatal|panic)");

	@BeforeClass
	public void loadResources() throws Exception {
		mainLocators = LayoutIdParser.parseLayoutIds("activity_main.xml");
		configLocators = LayoutIdParser.parseLayoutIds("activity_config.xml");

		try (InputStream is = getClass().getClassLoader().getResourceAsStream("miningtest.json")) {
			Assert.assertNotNull(is, "Could not find miningtest.json in test/resources");
			miningConfig = new Gson().fromJson(new InputStreamReader(is, StandardCharsets.UTF_8), JsonObject.class);
		}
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

		options.setCapability("appium:waitForIdleTimeout", 0);
		options.setCapability("appium:waitForSelectorTimeout", 30000);
		options.setCapability("appium:disableWindowAnimation", true);

		if (apkPath != null && !apkPath.isEmpty()) {
			options.setApp(apkPath);
		}

		driver = new AndroidDriver(URI.create("http://127.0.0.1:4723/").toURL(), options);
		wait = new WebDriverWait(driver, Duration.ofSeconds(20));
	}

	@Test(description = "Save production config, start mining, and verify 2 accepted blocks in LogsActivity within 300s")
	public void testMiningProductionFlow() {

		navigateToLogsActivity();
		wait.until(ExpectedConditions.invisibilityOfElementLocated(configLocators.get("topBarTitle")));

		By logsTextViewLocator = By.xpath("//android.widget.ScrollView//android.widget.TextView");
		wait.until(ExpectedConditions.visibilityOfElementLocated(logsTextViewLocator));

		// 5. Monitor LogsActivity for up to 300 seconds until 2 accepted blocks are
		// reported
		long deadlineMillis = System.currentTimeMillis() + Duration.ofSeconds(300).toMillis();
		String latestLogs = "";
		int acceptedShares = 0;

		while (System.currentTimeMillis() < deadlineMillis) {
			java.util.List<WebElement> logViews = driver.findElements(logsTextViewLocator);
			if (logViews.isEmpty()) {
				Assert.fail(
						"LogsActivity closed unexpectedly (pool connection refused or service stopped).\nLast captured logs:\n"
								+ latestLogs);
			}

			latestLogs = logViews.get(0).getText();

			// Fail fast if an error message appears in the console output
			String detectedError = findFatalLogError(latestLogs);
			if (detectedError != null) {
				Assert.fail("Fatal error detected in mining logs: " + detectedError + "\nFull console output:\n"
						+ latestLogs);
			}

			// Check rejected shares count if reported
			int rejectedShares = extractHighestMetric(latestLogs, REJECTED_SHARES_PATTERN);
			if (rejectedShares > 0) {
				Assert.fail(
						"Mining pool rejected " + rejectedShares + " share(s).\nFull console output:\n" + latestLogs);
			}

			// Check accepted shares count
			acceptedShares = extractHighestMetric(latestLogs, ACCEPTED_SHARES_PATTERN);
			if (acceptedShares >= 2) {
				break;
			}

			try {
				Thread.sleep(500); // Poll every 500ms so fast errors are captured before activity closes
			} catch (InterruptedException e) {
				Thread.currentThread().interrupt();
				Assert.fail("Test interrupted while monitoring mining logs");
			}
		}

		Assert.assertTrue(acceptedShares >= 2,
				String.format(
						"Timed out after 300s waiting for 2 accepted shares (observed: %d).\nLast captured logs:\n%s",
						acceptedShares, latestLogs));
	}

	@Test(description = "Verify Back-button confirmation dialog Cancel and Stop & Exit behavior on LogsActivity")
	public void testStopMiningDialog() {
		// 1. Navigate to ConfigActivity, save valid config, and launch LogsActivity
		navigateToLogsActivity();

		By logsTextViewLocator = By.xpath("//android.widget.ScrollView//android.widget.TextView");
		wait.until(ExpectedConditions.visibilityOfElementLocated(logsTextViewLocator));

		// Wait up to 60s for RandomX dataset generation to complete and mining to
		// actively run
		WebDriverWait initWait = new WebDriverWait(driver, Duration.ofSeconds(60));
		initWait.until(d -> {
			String logs = d.findElement(logsTextViewLocator).getText();
			// Adjust this condition to a string that ONLY appears AFTER RandomX dataset
			// finishes
			return logs.contains("H/s") || logs.contains("accepted") || logs.contains("job");
		});

		// 2. Trigger Back press to open the termination confirmation dialog
		driver.pressKey(new KeyEvent(AndroidKey.BACK));

		WebElement dialogTitle = wait
				.until(ExpectedConditions.visibilityOfElementLocated(By.xpath("//*[@text='Stop Mining Engine?']")));
		Assert.assertTrue(dialogTitle.isDisplayed(), "Stop Mining Engine dialog title not shown");

		WebElement dialogMessage = driver.findElement(By
				.xpath("//*[@text='Exiting this window will completely terminate background operations. Continue?']"));
		Assert.assertTrue(dialogMessage.isDisplayed(), "Stop Mining Engine dialog message not shown");

		// 3. Click "Cancel" and verify LogsActivity stays active
		WebElement cancelBtn = driver.findElement(By.id("android:id/button2"));
		Assert.assertEquals(cancelBtn.getText().toLowerCase(), "cancel");
		cancelBtn.click();

		wait.until(ExpectedConditions.invisibilityOfElementLocated(By.xpath("//*[@text='Stop Mining Engine?']")));
		Assert.assertFalse(driver.findElements(logsTextViewLocator).isEmpty(),
				"LogsActivity should remain open after clicking Cancel");

		// 4. Press Back again and click "Stop & Exit"
		driver.pressKey(new KeyEvent(AndroidKey.BACK));
		WebElement stopAndExitBtn = wait.until(ExpectedConditions.elementToBeClickable(By.id("android:id/button1")));
		Assert.assertEquals(stopAndExitBtn.getText().toLowerCase(), "stop & exit");
		stopAndExitBtn.click();

		// 5. Verify LogsActivity closes and returns cleanly to ConfigActivity
		WebElement configTopBar = new WebDriverWait(driver, Duration.ofSeconds(30))
				.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("topBarTitle")));
		Assert.assertTrue(configTopBar.isDisplayed(), "Did not return to ConfigActivity after Stop & Exit");
	}

	private void adjustCores(int targetCores) {
		WebElement coresText = driver.findElement(configLocators.get("input_cores"));
		WebElement corePlus = driver.findElement(configLocators.get("coreplus"));
		WebElement coreMinus = driver.findElement(configLocators.get("coreminus"));

		int current = Integer.parseInt(coresText.getText().trim());
		while (current < targetCores && corePlus.isEnabled()) {
			corePlus.click();
			current = Integer.parseInt(coresText.getText().trim());
		}
		while (current > targetCores && coreMinus.isEnabled()) {
			coreMinus.click();
			current = Integer.parseInt(coresText.getText().trim());
		}
	}

	private void assertNoValidationErrors() {
		String[] errorIds = { "error_address", "error_stratum", "error_port", "error_worker" };
		for (String errorId : errorIds) {
			for (WebElement el : driver.findElements(configLocators.get(errorId))) {
				if (el.isDisplayed() && !el.getText().isBlank()) {
					Assert.fail("Validation error shown on " + errorId + ": " + el.getText());
				}
			}
		}
	}

	private int extractHighestMetric(String logs, Pattern pattern) {
		int maxVal = 0;
		Matcher matcher = pattern.matcher(logs);
		while (matcher.find()) {
			int val = Integer.parseInt(matcher.group(1));
			if (val > maxVal) {
				maxVal = val;
			}
		}
		return maxVal;
	}

	private String findFatalLogError(String logs) {
		for (String line : logs.split("\\R")) {
			if (line.contains("WAM NATIVE CONSOLE") || line.startsWith("[Native Engine]")
					|| line.contains("Software caused connection abort")
					|| line.contains("Attempting automatic recovery")) {
				continue;
			}
			if (FATAL_LOG_ERROR_PATTERN.matcher(line).find()) {
				return line.trim();
			}
		}
		return null;
	}

	private void navigateToLogsActivity() {
		wait.until(ExpectedConditions.visibilityOfElementLocated(mainLocators.get("main")));
		wait.until(ExpectedConditions.elementToBeClickable(mainLocators.get("getStartedBtn"))).click();
		wait.until(ExpectedConditions.visibilityOfElementLocated(configLocators.get("topBarTitle")));

		WebElement addressInput = driver.findElement(configLocators.get("input_address"));
		WebElement stratumInput = driver.findElement(configLocators.get("input_stratum"));
		WebElement portInput = driver.findElement(configLocators.get("input_port"));
		WebElement workerInput = driver.findElement(configLocators.get("input_worker"));

		addressInput.clear();
		addressInput.sendKeys(miningConfig.get("address").getAsString());

		stratumInput.clear();
		stratumInput.sendKeys(miningConfig.get("stratum").getAsString());

		portInput.clear();
		portInput.sendKeys(String.valueOf(miningConfig.get("port").getAsInt()));

		workerInput.clear();
		if (miningConfig.has("name") && !miningConfig.get("name").isJsonNull()) {
			workerInput.sendKeys(miningConfig.get("name").getAsString());
		}

		if (miningConfig.has("cores")) {
			adjustCores(miningConfig.get("cores").getAsInt());
		}

		try {
			driver.hideKeyboard();
		} catch (Exception ignored) {
		}

		driver.findElement(configLocators.get("saveConfigBtn")).click();
		assertNoValidationErrors();

		driver.findElement(configLocators.get("startnativemining")).click();
		wait.until(ExpectedConditions.invisibilityOfElementLocated(configLocators.get("topBarTitle")));
	}

	@AfterMethod(alwaysRun = true)
	public void tearDown() {
		if (driver != null) {
			try {
				if (!driver.findElements(By.xpath("//android.widget.ScrollView//android.widget.TextView")).isEmpty()) {
					driver.pressKey(new KeyEvent(AndroidKey.BACK));
					WebElement stopBtn = new WebDriverWait(driver, Duration.ofSeconds(3))
							.until(ExpectedConditions.elementToBeClickable(By.id("android:id/button1")));
					stopBtn.click();
				}
			} catch (Exception ignored) {
			} finally {
				driver.quit();
			}
		}
	}
}
