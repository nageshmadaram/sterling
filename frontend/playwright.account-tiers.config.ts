import {defineConfig} from '@playwright/test';
import base from './playwright.stellar.config';
export default defineConfig({...base,testMatch:['account-tiers.spec.ts'],grep:undefined});
