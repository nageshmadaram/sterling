import React from 'react';
import {Pressable, Text, View} from 'react-native';
import {useSetTheme, useTheme} from '../store/useStore';
import {themeFor, type NativeThemeName} from '../styles/theme';
import {saveNativeTheme} from '../services/themePreference';

/** Native appearance selector: same palette governs tabs, forms and modals. */
export function ThemePicker() {
  const selected = useTheme();
  const setTheme = useSetTheme();
  const colors = themeFor(selected).colors;
  return <View accessibilityLabel="Appearance" style={{paddingVertical:12}}>
    <Text style={{color:colors.textBright,fontSize:14,fontWeight:'700',marginBottom:10}}>Appearance</Text>
    <View style={{flexDirection:'row',flexWrap:'wrap',gap:8}}>
      {(['light','dark','grey','stellar','stellar-dark'] as NativeThemeName[]).map(mode =>
        <Pressable key={mode}
          accessibilityRole="button"
          accessibilityLabel={mode+' theme'}
          accessibilityState={{selected:selected===mode}}
          onPress={()=>{setTheme(mode);void saveNativeTheme(mode);}}
          style={{flexGrow:1,flexBasis:'29%',minWidth:90,minHeight:44,justifyContent:'center',alignItems:'center',borderRadius:8,borderWidth:1,
            borderColor:selected===mode?colors.textBright:colors.border,
            backgroundColor:selected===mode?colors.textBright:colors.bgCard}}>
          <Text style={{fontWeight:'700',color:selected===mode?colors.background:colors.textBright}}>
            {mode==='grey'?'Grey':mode==='stellar'?'Stellar':mode==='stellar-dark'?'Stellar Dark':mode==='light'?'Light':'Dark'}
          </Text>
        </Pressable>
      )}
    </View>
  </View>;
}
