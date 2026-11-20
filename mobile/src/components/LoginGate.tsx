import React, { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Button, KeyboardAvoidingView, Linking, Platform, ScrollView, Text, TextInput, View } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import { useStore, useTheme } from '../store/useStore';
import { themeFor } from '../styles/theme';
import { loadOutbox, startRetryLoop } from '../services/preferences';
import { cleanMfaInput, mfaAutoAttempt, validMfaInput } from '../services/mfaInput';

type Challenge = {ticket: string; setup: boolean; secret: string; uri: string};
type Session = {access_token: string; refresh_token: string};

export default function LoginGate({ children }: { children: React.ReactNode }) {
  const currentTheme = useTheme();
  const palette = themeFor(currentTheme);
  const token = useStore(s => s.authToken);
  const host = useStore(s => s.apiHost);
  const [server, setServer] = useState(host);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [code, setCode] = useState('');
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [recovery, setRecovery] = useState<string[]>([]);
  const [confirmedSession, setConfirmedSession] = useState<Session | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const activeRequest = useRef<AbortController | null>(null);
  const epoch = useRef(0);
  const attemptedCode = useRef('');

  useEffect(() => () => {
    // Unmount can happen while fetch/JSON parsing is in progress.
    epoch.current += 1;
    activeRequest.current?.abort();
    activeRequest.current = null;
  }, []);

  const activateSession = (origin: string, session: Session) => {
    useStore.getState().setApiHost(origin);
    useStore.getState().setSession(session.access_token, session.refresh_token || '');
    void loadOutbox().then(() => {
      if (useStore.getState().authToken === session.access_token) startRetryLoop();
    });
    setPassword(''); setCode(''); setChallenge(null); setRecovery([]); setConfirmedSession(null);
  };

  const restartSignIn = () => {
    // Abort and invalidate late responses. A late successful verification must
    // never reopen a session after the user explicitly starts over.
    epoch.current += 1;
    activeRequest.current?.abort();
    activeRequest.current = null;
    pending.current = false;
    attemptedCode.current = '';
    setBusy(false); setError(''); setChallenge(null); setCode('');
    setRecoveryMode(false); setRecovery([]); setConfirmedSession(null); setPassword('');
  };

  const login = async () => {
    if (pending.current) return;
    const origin = server.trim().replace(/\/+$/, '');
    try {
      const url = new URL(origin);
      const local = ['localhost', '127.0.0.1', '10.0.2.2', '[::1]'].includes(url.hostname);
      if ((url.protocol !== 'https:' && !(local && url.protocol === 'http:')) ||
          url.username || url.password || url.search || url.hash || url.pathname !== '/') {
        throw new Error();
      }
    } catch {
      setError('Enter your SterlingHQ HTTPS server address. Local emulator addresses may use HTTP.');
      return;
    }
    if (!challenge && (!username.trim() || !password)) {
      setError('Enter your username and password.'); return;
    }
    if (challenge && !validMfaInput(code, recoveryMode)) {
      setError(recoveryMode ? 'Enter the complete 24-character recovery code.' : 'Enter exactly six digits.');
      return;
    }

    if (challenge) attemptedCode.current = mfaAutoAttempt(challenge.ticket, code, challenge.setup, recoveryMode);
    pending.current = true;
    setBusy(true);
    setError('');
    const currentEpoch = epoch.current;
    const controller = new AbortController();
    activeRequest.current = controller;
    const timer = setTimeout(() => controller.abort(), 20_000);
    const isCurrent = () => epoch.current === currentEpoch && !controller.signal.aborted;
    try {
      if (challenge) {
        const endpoint = challenge.setup ? '/api/v1/auth/mfa/enroll/confirm' : '/api/v1/auth/mfa/verify';
        const response = await fetch(`${origin}${endpoint}`, {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({challenge_token: challenge.ticket, code}), signal: controller.signal,
        });
        if (!isCurrent()) return;
        if (!response.ok) throw new Error('Authenticator code not accepted or challenge expired.');
        const result = await response.json();
        if (!isCurrent()) return;
        if (challenge.setup) {
          if (!result.session?.access_token || !Array.isArray(result.recovery_codes) || result.recovery_codes.length !== 8) {
            throw new Error('Invalid recovery enrollment response. Session refused.');
          }
          setConfirmedSession(result.session);
          setRecovery(result.recovery_codes);
        } else {
          if (!result.access_token || !result.refresh_token) throw new Error('Invalid session response.');
          activateSession(origin, result);
        }
        return;
      }
      const response = await fetch(`${origin}/api/v1/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ username: username.trim(), password }).toString(),
        signal: controller.signal,
      });
      if (!isCurrent()) return;
      if (!response.ok) throw new Error(response.status === 401 ? 'Username or password was not accepted.' : 'Sign-in is unavailable. Try again shortly.');
      const result = await response.json();
      if (!isCurrent()) return;
      if (result.requires_totp !== true || !result.challenge_token) throw new Error('Server did not require MFA. Login refused.');
      const next: Challenge = {ticket: String(result.challenge_token), setup: Boolean(result.setup_required), secret: '', uri: ''};
      if (next.setup) {
        const setup = await fetch(`${origin}/api/v1/auth/mfa/enroll/start`, {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({challenge_token: next.ticket}), signal: controller.signal,
        });
        if (!isCurrent()) return;
        if (!setup.ok) throw new Error('Unable to configure authenticator.');
        const enrolled = await setup.json();
        if (!isCurrent()) return;
        if (!enrolled.secret || !enrolled.otpauth_uri) throw new Error('Authenticator enrollment response invalid.');
        next.secret = enrolled.secret;
        next.uri = enrolled.otpauth_uri;
      }
      setChallenge(next); setCode(''); setRecoveryMode(false); setPassword('');
      attemptedCode.current = '';
    } catch (e) {
      if (isCurrent())
        setError(e instanceof Error && e.name !== 'AbortError' ? e.message : 'Connection timed out. Check the server address.');
      else if (epoch.current === currentEpoch && controller.signal.aborted)
        setError('Connection timed out. Start sign-in again.');
    } finally {
      clearTimeout(timer);
      if (activeRequest.current === controller) {
        activeRequest.current = null;
        pending.current = false;
        if (epoch.current === currentEpoch) setBusy(false);
      }
    }
  };

  useEffect(() => {
    // Only TOTP (never recovery) auto-verifies. Keep the manual button as fallback.
    const attempt = challenge && !confirmedSession
      ? mfaAutoAttempt(challenge.ticket, code, challenge.setup, recoveryMode) : '';
    if (!attempt) { attemptedCode.current = ''; return; }
    if (busy || pending.current || attemptedCode.current === attempt) return;
    const handle = setTimeout(() => {
      if (pending.current || attemptedCode.current === attempt) return;
      attemptedCode.current = attempt;
      void login();
    }, 280);
    return () => clearTimeout(handle);
  }, [challenge, code, recoveryMode, confirmedSession, busy]);

  const pasteCode = async () => {
    const currentEpoch = epoch.current;
    try {
      const text = await Clipboard.getStringAsync();
      if (currentEpoch !== epoch.current) return;
      const next = cleanMfaInput(text, recoveryMode);
      if (!validMfaInput(next, recoveryMode)) {
        setError('Clipboard does not contain a valid authenticator or recovery code.');
        return;
      }
      setError(''); setCode(next);
    } catch {
      if (currentEpoch === epoch.current)
        setError('Clipboard unavailable. Long-press the field to paste instead.');
    }
  };

  const openAuthenticator = async () => {
    const target = challenge?.setup ? challenge.uri : 'otpauth://';
    if (!target) return;
    try {
      const supported = await Linking.canOpenURL(target);
      if (!supported) throw new Error('No compatible handler');
      await Linking.openURL(target);
    } catch {
      setError('Could not open an installed authenticator. Switch to your authenticator manually and return to paste the code.');
    }
  };

  if (token) return <>{children}</>;
  const input = { color: palette.colors.textBright, borderColor: palette.colors.border, borderWidth: 1, padding: 12, marginVertical: 8, borderRadius: 6 };
  if (confirmedSession && recovery.length) return <View style={{flex:1,justifyContent:'center',padding:24,backgroundColor:palette.colors.background}}>
    <Text style={{color:palette.colors.textBright,fontSize:22}}>Save recovery codes</Text>
    <Text style={{color:palette.colors.textBright}}>Store these one-time codes offline. They will not be displayed again.</Text>
    <Text selectable style={{color:palette.colors.textBright,marginVertical:16}}>{recovery.join('\n')}</Text>
    <Button title="I've saved the codes" onPress={()=>activateSession(server.trim().replace(/\/+$/, ''), confirmedSession)} />
  </View>;
  return <KeyboardAvoidingView style={{flex:1,backgroundColor:palette.colors.background}} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{flexGrow:1,justifyContent:'center',padding:24}}>
    <View>
      <Text style={{color:palette.colors.textBright,fontSize:24,marginBottom:20}}>Sign in to SterlingHQ</Text>
      <TextInput accessibilityLabel="Server address" placeholder="https://your-sterling-server" placeholderTextColor={palette.colors.textMuted} style={input} value={server} onChangeText={setServer} autoCapitalize="none" keyboardType="url" editable={!busy} />
      {!challenge ? <>
        <TextInput accessibilityLabel="Username" placeholder="Username" placeholderTextColor={palette.colors.textMuted} style={input} value={username} onChangeText={setUsername} autoCapitalize="none" autoCorrect={false} editable={!busy}/>
        <TextInput accessibilityLabel="Password" placeholder="Password" placeholderTextColor={palette.colors.textMuted} style={input} value={password} onChangeText={setPassword} secureTextEntry editable={!busy} onSubmitEditing={()=>void login()}/>
      </> : <>
        <Text style={{color:palette.colors.textBright,fontSize:18}}>{challenge.setup ? 'Add this key to your authenticator' : 'Verify your authenticator'}</Text>
        {challenge.setup && <Text selectable style={{color:palette.colors.textBright,marginVertical:12}}>{challenge.secret}</Text>}
        <Button title="Open authenticator app" onPress={()=>void openAuthenticator()} disabled={busy} />
        <Text style={{color:palette.colors.textMuted}}>App handoff is best effort. Return here to paste or autofill your code.</Text>
        {!challenge.setup && <Button title={recoveryMode ? 'Use 6-digit authenticator' : 'Use recovery code'} onPress={()=>{
          attemptedCode.current = ''; setCode(''); setRecoveryMode(v=>!v); setError('');
        }} disabled={busy}/>}
        <TextInput accessibilityLabel={recoveryMode ? 'Recovery code' : '6-digit authenticator code'}
          placeholder={recoveryMode ? '24-character recovery code' : '6-digit code'} placeholderTextColor={palette.colors.textMuted}
          style={input} value={code} onChangeText={value=>setCode(cleanMfaInput(value,recoveryMode))}
          keyboardType={recoveryMode ? 'default' : 'number-pad'}
          autoComplete={recoveryMode ? 'off' : 'one-time-code'}
          textContentType={recoveryMode ? 'none' : 'oneTimeCode'}
          autoCapitalize="none" autoCorrect={false} editable={!busy} maxLength={24}/>
        <Button title="Paste code" onPress={()=>void pasteCode()} disabled={busy}/>
        {!recoveryMode && <Text style={{color:palette.colors.textMuted}}>Six digits verify automatically.</Text>}
        <Button title="Restart sign-in" onPress={restartSignIn}/>
      </>}
      {error ? <Text accessibilityRole="alert" style={{color:palette.colors.red,marginVertical:12}}>{error}</Text> : null}
      {busy ? <ActivityIndicator /> : <Button title={challenge ? challenge.setup ? 'Activate authenticator' : 'Verify and sign in' : 'Sign in'} onPress={()=>void login()} />}
    </View>
    </ScrollView>
  </KeyboardAvoidingView>;
}
