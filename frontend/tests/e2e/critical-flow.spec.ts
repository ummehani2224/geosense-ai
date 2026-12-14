import { expect, test } from '@playwright/test';

test.describe('GeoSense AI Critical E2E Workflow', () => {
  test('landing -> demo login -> overview -> explorer -> downscaling -> reports & alerts', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByText('See pollution beyond the visible.')).toBeVisible();

    await page.getByRole('link', { name: /Sign in/i }).first().click();
    await expect(page).toHaveURL(/\/login/);

    await page.getByRole('button', { name: /Fill Researcher Demo/i }).click();
    await page.getByRole('button', { name: /^Sign in$/i }).click();

    await expect(page).toHaveURL(/\/app\/overview/);
    await expect(page.getByText(/Environmental Overview/i)).toBeVisible();

    await page.getByRole('link', { name: /Geospatial Explorer/i }).click();
    await expect(page.getByText(/Interactive multi-layer GIS workspace/i)).toBeVisible();

    await page.getByRole('link', { name: /Downscaling Lab/i }).click();
    await expect(page.getByText(/Original Coarse Satellite Observation/i)).toBeVisible();

    await page.getByRole('link', { name: /Reports & Alerts/i }).click();
    await expect(page.getByText(/Environmental Report Generator/i)).toBeVisible();
  });
});
