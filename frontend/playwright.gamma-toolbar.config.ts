import {defineConfig} from '@playwright/test';
import base from './playwright.delivery.config';
export default defineConfig({...base,testMatch:['gamma-toolbar.spec.ts'],outputDir:'test-results/gamma-toolbar'});
